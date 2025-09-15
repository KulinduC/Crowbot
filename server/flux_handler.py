import asyncio
import time
import torch
import io
from dataclasses import dataclass
from typing import Dict, List
import discord
from diffusers import FluxPipeline

@dataclass
class FluxRequest:
    interaction: discord.Interaction
    prompt: str
    timestamp: float
    user_id: int

class FluxHandler:
    def __init__(self, flux_timeout: int = 120, max_flux_workers: int = 2, 
                 max_flux_per_user: int = 3, rate_limit_window: int = 60,
                 model_path: str = "/home/axpserver/CrowBot/flux"):
        self.flux_queue = asyncio.Queue()
        self.flux_timeout = flux_timeout
        self.max_flux_workers = max_flux_workers
        self.max_flux_per_user = max_flux_per_user
        self.rate_limit_window = rate_limit_window
        self.user_flux_timestamps: Dict[int, List[float]] = {}
        
        # Initialize FluxPipeline
        self.pipe = None
        self._initialize_pipeline(model_path)
    
    def _initialize_pipeline(self, model_path: str):
        """Initialize the FluxPipeline with GPU support"""
        try:
            print("Initializing FluxPipeline...")
            self.pipe = FluxPipeline.from_pretrained(
                model_path, 
                torch_dtype=torch.bfloat16
            )
            
            # Use GPU if available
            if torch.cuda.is_available():
                self.pipe = self.pipe.to("cuda")
                print("FluxPipeline loaded on GPU")
            else:
                print("GPU not available")
            
            # Enable sequential CPU offloading for memory management
            self.pipe.enable_sequential_cpu_offload()
            print("FluxPipeline initialization complete")
            
        except Exception as e:
            print(f"Error initializing FluxPipeline: {e}")
            self.pipe = None

    def flux_rate_limited(self, user_id: int) -> bool:
        now = time.time()
        if user_id not in self.user_flux_timestamps:
            self.user_flux_timestamps[user_id] = []
        # keep only events in window
        self.user_flux_timestamps[user_id] = [
            ts for ts in self.user_flux_timestamps[user_id] if now - ts < self.rate_limit_window
        ]
        return len(self.user_flux_timestamps[user_id]) >= self.max_flux_per_user

    def add_flux_timestamp(self, user_id: int):
        now = time.time()
        if user_id not in self.user_flux_timestamps:
            self.user_flux_timestamps[user_id] = []
        self.user_flux_timestamps[user_id].append(now)

    def generate_flux_image(self, prompt: str) -> bytes:
        """Generate an image using FluxPipeline (synchronous version for workers)"""
        if not self.pipe:
            raise Exception("FluxPipeline not initialized")
        
        try:
            # Generate image using the pipeline
            image = self.pipe(
                prompt, 
                guidance_scale=0.0, 
                output_type="pil", 
                num_inference_steps=4, 
                max_sequence_length=256, 
                generator=torch.Generator("cuda")
            ).images[0]
            
            # Progressive compression - start with high quality and reduce if needed
            for quality in [100, 95, 90, 85, 80, 75, 70, 60, 50]:
                try:
                    img_byte_arr = io.BytesIO()
                    image.save(img_byte_arr, format='JPEG', quality=quality, optimize=True)
                    img_byte_arr.seek(0)
                    image_bytes = img_byte_arr.getvalue()
                    
                    if len(image_bytes) <= 25 * 1024 * 1024:  # 25MB Discord limit
                        print(f"Image compressed successfully with JPEG quality {quality}")
                        return image_bytes
                        
                except Exception as e:
                    print(f"Error saving JPEG with quality {quality}: {e}")
            
            # Fallback: return smallest version if all else fails
            print("Warning: Could not compress image to under 25MB, using lowest quality")
            img_byte_arr = io.BytesIO()
            image.save(img_byte_arr, format='JPEG', quality=30, optimize=True)
            img_byte_arr.seek(0)
            return img_byte_arr.getvalue()
            
        except Exception as e:
            print(f"Flux generation error: {e}")
            raise e


    async def enqueue_flux_request(self, interaction: discord.Interaction, prompt: str) -> bool:
        """Add a flux request to the processing queue with rate limiting"""
        user_id = interaction.user.id
        
        # Check rate limiting
        if self.flux_rate_limited(user_id):
            await interaction.response.send_message(
                f"You're sending too many flux requests. Please wait {self.rate_limit_window} seconds between requests.",
                ephemeral=True
            )
            return False
        
        await interaction.response.defer()
        
        # Create flux request
        flux_request = FluxRequest(
            interaction=interaction,
            prompt=prompt,
            timestamp=time.time(),
            user_id=user_id
        )
        
        # Add to queue
        await self.flux_queue.put(flux_request)
        
        # Add timestamp for rate limiting
        self.add_flux_timestamp(user_id)
        
        # Show queue position
        # queue_size = self.flux_queue.qsize()
        # if queue_size > 1:
        #     await interaction.followup.send(
        #         f"Your flux request has been queued. Position: {queue_size}",
        #         ephemeral=True
        #     )
        
        return True

    async def process_flux_requests(self):
        """Process flux requests from the queue with multiple workers"""
        workers = []
        for i in range(self.max_flux_workers):
            worker = asyncio.create_task(self.flux_worker(f"FluxWorker-{i+1}"))
            workers.append(worker)
        
        # Wait for all workers
        await asyncio.gather(*workers, return_exceptions=True)

    async def flux_worker(self, worker_name: str):
        """Individual worker to process flux requests"""
        print(f"{worker_name} started")
        while True:
            try:
                # Get flux request from queue with timeout
                flux_request = await asyncio.wait_for(
                    self.flux_queue.get(), 
                    timeout=1.0
                )
                
                print(f"{worker_name} processing flux request from {flux_request.interaction.user.name}")
                
                # Process the flux request
                image_bytes = await asyncio.get_running_loop().run_in_executor(
                    None, 
                    self.generate_flux_image, 
                    flux_request.prompt
                )
                
                # Send response
                try:
                    embed = discord.Embed(
                        title="Flux Image Generation",
                        description=f"**Prompt:** {flux_request.prompt}",
                        color=discord.Color.blue()
                    )
                    embed.set_footer(text=f"Generated for {flux_request.interaction.user.display_name}")
                    
                    # Create file object for Discord upload
                    file = discord.File(
                        io.BytesIO(image_bytes), 
                        filename=f"flux_image_{flux_request.user_id}.png"
                    )
                    
                    # Send the image with embed
                    await flux_request.interaction.followup.send(
                        embed=embed,
                        file=file
                    )
                        
                except discord.NotFound:
                    print(f"{worker_name}: Interaction not found (expired)")
                except Exception as e:
                    print(f"{worker_name}: Error sending response: {e}")
                    await flux_request.interaction.followup.send(
                        "Failed to generate image. Please try again.", 
                    )
                
                # Mark task as done
                self.flux_queue.task_done()
                
            except asyncio.TimeoutError:
                # No requests in queue, continue
                continue
            except Exception as e:
                print(f"{worker_name} error: {e}")
                # Mark task as done even if there was an error
                try:
                    await flux_request.interaction.followup.send(
                        f"Error generating image: {str(e)}", 
                    )
                except:
                    pass
                self.flux_queue.task_done()