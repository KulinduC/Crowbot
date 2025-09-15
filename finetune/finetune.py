import torch
from unsloth import FastLanguageModel, is_bfloat16_supported
from trl import SFTTrainer
from transformers import TrainingArguments
from transformers import AutoTokenizer
from datasets import load_dataset
from datasets import Dataset
import json

max_seq_length = 4096  # Use a reasonable sequence length for your data
dtype = None
model_name = "unsloth/Meta-Llama-3.1-8B-Instruct"

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=model_name,
    max_seq_length=max_seq_length,
    dtype=dtype,  # Automatically detects bfloat16 or float16
    load_in_4bit=False,  # Enables 4-bit quantization for efficiency
)

# Set up LoRA adapters on the model
model = FastLanguageModel.get_peft_model(
    model,
    r=64,  # Rank of the LoRA matrices (controls model's capacity)
    target_modules=[
        "q_proj", "k_proj", "v_proj", "o_proj",
        "gate_proj", "up_proj", "down_proj"
    ],  # Apply LoRA to key linear layers
    lora_alpha=128,
    lora_dropout=0.05,
    bias="none",
    use_gradient_checkpointing="unsloth",
    random_state=3407,
    use_rslora = False,
    loftq_config = None,
)


with open('fine_tuning_data.json', 'r', encoding='utf-8') as f:
    raw_data = json.load(f)

dataset = Dataset.from_list(raw_data)

def format_chat(batch):
    # batch["messages"] is a list where each item is one conversation (list of {role, content})
    texts = [
        tokenizer.apply_chat_template(conv, tokenize=False, add_generation_prompt=False)
        for conv in batch["messages"]
    ]
    return {"text": texts}

dataset = dataset.map(format_chat, batched=True, remove_columns=["messages"])


trainer = SFTTrainer(
    model=model,
    tokenizer=tokenizer,
    train_dataset=dataset,
    dataset_text_field="text",
    max_seq_length=max_seq_length,
    dataset_num_proc=2,
    packing=True,
    args=TrainingArguments(
        per_device_train_batch_size=2,
        gradient_accumulation_steps=32,
        num_train_epochs=3,
        warmup_ratio=0.10,
        learning_rate=1e-4,
        # Ensure fp16 is enabled and bf16 is disabled for your setup
        fp16=False,
        bf16=is_bfloat16_supported(),
        logging_steps=1,
        # Use an optimizer compatible with full precision training
        optim="adamw_torch_fused",
        weight_decay=0.01,
        lr_scheduler_type="linear",
        seed=3407,
        output_dir="outputs",
        logging_dir="logs",  # Add logging directory
        save_strategy="epoch",  # Save model after each epoch
        report_to=[],  # Disable reporting to external services
    ),
)


trainer.train()

# Save the fine-tuned model as GGUF
model.save_pretrained_gguf("crowbot_model", tokenizer, quantization_method="f16")

print("Training complete! Model saved as GGUF file: crowbot_model.gguf")