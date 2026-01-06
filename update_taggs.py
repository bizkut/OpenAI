#!/usr/bin/env python3
"""
Update TAGGS.cs with new Card Sets from cards.json
"""

import json
import re
import os
import argparse
from typing import List, Dict, Set

def load_cards(json_path: str) -> List[Dict]:
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_taggs(path: str) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()

def extract_existing_sets(content: str) -> Set[str]:
    # Find TAG_CARD_SET block
    match = re.search(r'public enum TAG_CARD_SET\s*\{([^}]+)\}', content, re.DOTALL)
    if not match:
        return set()
    
    enum_body = match.group(1)
    # Extract names
    names = re.findall(r'\s*([A-Za-z0-9_]+)\s*=', enum_body)
    return set(names)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cards', default='cards.json')
    parser.add_argument('--taggs', default='OpenAI/OpenAI/Ai/TAGGS.cs')
    args = parser.parse_args()
    
    print(f"Loading cards from {args.cards}...")
    cards = load_cards(args.cards)
    
    # Extract all unique sets
    all_sets = set()
    for card in cards:
        if card.get('set'):
            all_sets.add(card.get('set'))
            
    print(f"Found {len(all_sets)} unique sets in JSON.")
    
    # Load TAGGS.cs
    taggs_content = load_taggs(args.taggs)
    existing_sets = extract_existing_sets(taggs_content)
    print(f"Found {len(existing_sets)} existing sets in TAGGS.cs.")
    
    # Find new sets
    new_sets = []
    for s in sorted(all_sets):
        # Sanitize set name to be a valid enum identifier
        clean_name = re.sub(r'[^A-Za-z0-9_]', '_', s)
        # Handle cases where set name starts with digit
        if clean_name[0].isdigit():
            clean_name = '_' + clean_name
            
        if clean_name not in existing_sets:
            new_sets.append(clean_name)
    
    print(f"New sets to add: {len(new_sets)}")
    
    if not new_sets:
        print("TAGGS.cs is up to date.")
        return
        
    # Generate enum entries
    # Start IDs from 1000 to avoid conflict with existing manual IDs
    start_id = 1000
    
    updates = []
    for s in new_sets:
        updates.append(f"        {s} = {start_id},")
        start_id += 1
        
    print("generated updates:")
    print("\n".join(updates[:10]))
    print("...")
    
    # Write to file
    # We can use python to insert before the closing brace of TAG_CARD_SET
    
    updated_content = re.sub(
        r'(public enum TAG_CARD_SET\s*\{[^}]*)(\s*\})',
        r'\1' + '\n' + '\n'.join(updates) + r'\2',
        taggs_content,
        count=1,
        flags=re.DOTALL
    )
    
    with open(args.taggs, 'w', encoding='utf-8') as f:
        f.write(updated_content)
        
    print(f"Updated {args.taggs} with {len(new_sets)} new sets.")

if __name__ == "__main__":
    main()
