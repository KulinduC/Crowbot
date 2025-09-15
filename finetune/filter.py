import json
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any

# Get the directory where this script is located
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(SCRIPT_DIR, "data")
OUTPUT_PATH = os.path.join(SCRIPT_DIR, "fine_tuning_data.json")


def format_message_content(message: Dict[str, Any], include_user_info: bool = True) -> str:
        """
        Formats message content - cleaned version with optional user info.
        """
        # Get the actual message content
        content = message.get('content', '').strip()
        
        # Skip messages that are just attachments or empty
        if not content:
            return ""
        
        if include_user_info:
            # Get user info for context
            author = message['author']
            nickname = author.get('nickname', '')
            username = author.get('name', '')
            display_name = nickname if nickname else username
            
            # Get role names (only include important ones)
            role_names = [role['name'] for role in author.get('roles', []) 
                         if role['name'] in ['Brother', 'Grads', 'admin', 'President', 'Vice President']]
            # Format roles as a single bracketed list, e.g. [President,Brother]
            roles_str = (f" [{','.join(role_names)}]") if role_names else ""
            
            # Add user info as a subtle prefix
            user_prefix = f"{display_name}{roles_str}: "
            return user_prefix + content
        
        return content

def process_discord_data(directory_path: str, output_file: str = "fine_tuning_data.json"):
    all_conversations = []

    for filename in os.listdir(directory_path):
        if filename.endswith('.json'):
            file_path = os.path.join(directory_path, filename)
            print(f"Processing {filename}...")
            
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                messages = data.get('messages', [])
                
                # Sort messages by timestamp
                messages.sort(key=lambda x: datetime.fromisoformat(x['timestamp']))

                if not messages:
                    continue

                current_conversation = []
                
                for i, msg in enumerate(messages):
                    # Skip messages from bots
                    if msg['author'].get('isBot', False):
                        continue

                    formatted_content = format_message_content(msg, include_user_info=True)

                    # Skip empty messages
                    if not formatted_content.strip():
                        continue
                    
                    # A new conversation starts if:
                    # 1. It's the very first message.
                    # 2. The time gap since the last message from a different author is significant (e.g., > 30 minutes).
                    # 3. The current message is from the same author as the last one, and the time gap is long.
                    time_gap_threshold = timedelta(minutes=30)
                    is_new_conversation = False
                    if i > 0:
                        last_msg = messages[i-1]
                        time_diff = datetime.fromisoformat(msg['timestamp']) - datetime.fromisoformat(last_msg['timestamp'])
                        if time_diff > time_gap_threshold:
                            is_new_conversation = True
                        elif last_msg['author']['id'] == msg['author']['id']:
                            # If same author, but long gap, treat as new user input
                            if time_diff > timedelta(minutes=5): 
                                is_new_conversation = True
                    else:
                        is_new_conversation = True

                    if is_new_conversation and current_conversation:
                        if len(current_conversation) >= 2: # A conversation needs at least a user and an assistant message
                            all_conversations.append({"messages": current_conversation})
                        # Start a new conversation
                        current_conversation = []

                    # Assign roles based on turns
                    if (not current_conversation or current_conversation[-1]['role'] == 'assistant'):
                        role = "user"
                    else:
                        role = "assistant"
                    
                    # If the next message is from the same author, it's a multi-line message from the same person
                    if current_conversation and msg['author']['id'] == messages[i-1]['author']['id']:
                        current_conversation[-1]['content'] += "\n" + formatted_content
                    else:
                        current_conversation.append({
                            "role": role, 
                            "content": formatted_content
                        })
                
                # Append the last conversation if it's a valid one
                if len(current_conversation) >= 2:
                    all_conversations.append({"messages": current_conversation})
            
            except Exception as e:
                print(f"Error processing {filename}: {e}")

    unique_convos = []
    seen = set()
    for conv in all_conversations:
        # Convert to a string to make it hashable
        conv_str = json.dumps(conv, sort_keys=True)
        if conv_str not in seen:
            seen.add(conv_str)
            unique_convos.append(conv)
    
    print(f"\nTotal unique conversations: {len(unique_convos)}")
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(unique_convos, f, indent=2, ensure_ascii=False)
    
    print(f"Saved fine-tuning data to {output_file}")
    
    return unique_convos

if __name__ == "__main__":
    processed_data = process_discord_data(DATA_PATH, OUTPUT_PATH)