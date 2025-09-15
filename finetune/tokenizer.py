from transformers import AutoTokenizer
import json
import numpy as np

model_id = "unsloth/llama-3.1-8b-instruct"
tokenizer = AutoTokenizer.from_pretrained(model_id, force_download=True)

with open('fine_tuning_data.json', 'r', encoding='utf-8') as f:
    conversations = json.load(f)

lengths = []
for conv in conversations:
    text = tokenizer.apply_chat_template(conv["messages"], tokenize=False, add_generation_prompt=False)
    token_length = len(tokenizer(text, return_tensors="pt").input_ids[0])
    lengths.append(token_length)

# Calculate and print the statistics
print(f"Number of conversations: {len(lengths)}")
print(f"Average token length: {np.mean(lengths):.2f}")
print(f"Max token length: {np.max(lengths)}")
print(f"95th percentile token length: {np.percentile(lengths, 95):.2f}")