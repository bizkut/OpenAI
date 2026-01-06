#!/usr/bin/env python3
"""
Card Database Updater for Silverfish AI
Parses cards.json and updates:
1. _carddb.txt - Card stats in XML format
2. CardDB.cs - Adds new cardIDEnum entries

Usage:
    python update_carddb.py [--cards cards.json] [--output-dir OpenAI/Ai]
"""

import json
import re
import os
import argparse
from pathlib import Path
from typing import Dict, List, Set, Tuple

# Card type mapping (Hearthstone JSON -> Silverfish)
TYPE_MAP = {
    "MINION": 4,      # MOB
    "SPELL": 5,       # SPELL
    "WEAPON": 7,      # WEAPON
    "HERO_POWER": 10, # HEROPWR
    "ENCHANTMENT": 6, # ENCHANTMENT
    "HERO": 3,        # HERO
}

# Rarity mapping
RARITY_MAP = {
    "FREE": 0,
    "COMMON": 1,
    "RARE": 3,
    "EPIC": 4,
    "LEGENDARY": 5,
}


# Class mapping (String -> ID from TAGGS.cs)
CLASS_MAP = {
    "DEATHKNIGHT": 1,
    "DRUID": 2,
    "HUNTER": 3,
    "MAGE": 4,
    "PALADIN": 5,
    "PRIEST": 6,
    "ROGUE": 7,
    "SHAMAN": 8,
    "WARLOCK": 9,
    "WARRIOR": 10,
    "DREAM": 11,
    "NEUTRAL": 12,
    "WHIZBANG": 13,
    "DEMONHUNTER": 14,
}

# Race mapping
RACE_MAP = {
    "BLOODELF": 1,
    "DRAENEI": 2,
    "DWARF": 3,
    "GNOME": 4,
    "GOBLIN": 5,
    "HUMAN": 6,
    "NIGHTELF": 7,
    "ORC": 8,
    "TAUREN": 9,
    "TROLL": 10,
    "UNDEAD": 11,
    "WORGEN": 12,
    "GOBLIN2": 13,
    "MURLOC": 14,
    "DEMON": 15,
    "SCOURGE": 16,
    "MECHANICAL": 17,
    "ELEMENTAL": 18,
    "OGRE": 19,
    "BEAST": 20,
    "TOTEM": 21,
    "NERUBIAN": 22,
    "PIRATE": 23,
    "DRAGON": 24,
    "ALL": 26,
    "QUILBOAR": 43,
    "NAGA": 92,
    # Add others as needed
}

def load_cards(json_path: str) -> List[Dict]:
    """Load cards from JSON file."""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def sanitize_name(name: str) -> str:
    """Convert card name to Silverfish internal name format."""
    if not name:
        return ""
    # Remove special characters, convert to lowercase
    name = re.sub(r'[^a-zA-Z0-9]', '', name.lower())
    return name


def card_to_xml(card: Dict) -> str:
    """Convert a card JSON object to Silverfish XML format."""
    card_id = card.get("id", "")
    name = sanitize_name(card.get("name", ""))
    cost = card.get("cost", 0)
    attack = card.get("attack", 0)
    health = card.get("health", 0)
    # Default to NONE (0) for unknown types to avoid crashing logic that expects valid Mobs
    card_type = TYPE_MAP.get(card.get("type", ""), 0) 
    rarity = RARITY_MAP.get(card.get("rarity", "FREE"), 0)
    
    # Class and Race
    card_class = CLASS_MAP.get(card.get("cardClass", "NEUTRAL"), 12)
    race = RACE_MAP.get(card.get("race", ""), 0)
    
    xml = f'<Entity version="1" CardID="{card_id}">\n'
    xml += f'  <Tag enumID="185" type="String">{name}</Tag>\n'
    xml += f'  <Tag enumID="48" value="{cost}"/>\n'
    xml += f'  <Tag enumID="47" value="{attack}"/>\n'
    xml += f'  <Tag enumID="45" value="{health}"/>\n'
    xml += f'  <Tag enumID="202" value="{card_type}"/>\n'
    xml += f'  <Tag enumID="203" value="{rarity}"/>\n'
    
    # Add Class tag (199)
    xml += f'  <Tag enumID="199" value="{card_class}"/>\n'
    
    # Add Race tag (200) if valid
    if race > 0:
        xml += f'  <Tag enumID="200" value="{race}"/>\n'

    xml += '</Entity>'
    
    return xml


def load_existing_card_ids(carddb_path: str) -> Set[str]:
    """Extract existing card IDs from _carddb.txt."""
    existing_ids = set()
    if not os.path.exists(carddb_path):
        return existing_ids
    
    with open(carddb_path, 'r', encoding='utf-8') as f:
        content = f.read()
        # Match CardID="..." in XML
        matches = re.findall(r'CardID="([^"]+)"', content)
        existing_ids.update(matches)
    
    return existing_ids


def load_existing_enum_ids(carddb_cs_path: str) -> Set[str]:
    """Extract existing enum IDs from CardDB.cs."""
    existing_ids = set()
    if not os.path.exists(carddb_cs_path):
        return existing_ids
    
    with open(carddb_cs_path, 'r', encoding='utf-8') as f:
        content = f.read()
        # Find the cardIDEnum block
        enum_match = re.search(r'public enum cardIDEnum\s*\{([^}]+)\}', content, re.DOTALL)
        if enum_match:
            enum_content = enum_match.group(1)
            # Extract enum values
            matches = re.findall(r'\b([A-Za-z_][A-Za-z0-9_]*)\b', enum_content)
            existing_ids.update(matches)
    
    return existing_ids


def sanitize_enum_name(card_id: str) -> str:
    """Convert card ID to valid C# enum name."""
    # Replace invalid characters with underscore
    enum_name = re.sub(r'[^A-Za-z0-9_]', '_', card_id)
    # Ensure it doesn't start with a digit
    if enum_name and enum_name[0].isdigit():
        enum_name = '_' + enum_name
    return enum_name


def update_carddb_txt(cards: List[Dict], output_path: str, existing_ids: Set[str]) -> Tuple[int, int]:
    """Update _carddb.txt with new cards."""
    new_cards = []
    updated = 0
    
    for card in cards:
        card_id = card.get("id", "")
        if not card_id:
            continue
        
        if card_id not in existing_ids:
            xml = card_to_xml(card)
            new_cards.append(xml)
            updated += 1
    
    if new_cards:
        # Append new cards to file
        with open(output_path, 'a', encoding='utf-8') as f:
            f.write('\n')
            f.write('\n'.join(new_cards))
            f.write('\n')
    
    return updated, len(existing_ids)


def generate_enum_additions(cards: List[Dict], existing_enums: Set[str]) -> List[str]:
    """Generate new enum entries for CardDB.cs."""
    new_enums = []
    
    for card in cards:
        card_id = card.get("id", "")
        if not card_id:
            continue
        
        enum_name = sanitize_enum_name(card_id)
        if enum_name not in existing_enums:
            new_enums.append(enum_name)
    
    # Sort and deduplicate
    new_enums = sorted(set(new_enums))
    return new_enums


def main():
    parser = argparse.ArgumentParser(description='Update Silverfish card database from cards.json')
    parser.add_argument('--cards', default='cards.json', help='Path to cards.json')
    parser.add_argument('--carddb', default='OpenAI/OpenAI/_carddb.txt', help='Path to _carddb.txt')
    parser.add_argument('--carddb-cs', default='OpenAI/OpenAI/Ai/CardDB.cs', help='Path to CardDB.cs')
    parser.add_argument('--dry-run', action='store_true', help='Show changes without applying')
    
    args = parser.parse_args()
    
    # Resolve paths relative to script location
    script_dir = Path(__file__).parent
    cards_path = script_dir / args.cards
    carddb_path = script_dir / args.carddb
    carddb_cs_path = script_dir / args.carddb_cs
    
    print(f"Loading cards from: {cards_path}")
    cards = load_cards(str(cards_path))
    print(f"Loaded {len(cards)} cards from JSON")
    
    # Load existing IDs
    existing_card_ids = load_existing_card_ids(str(carddb_path))
    existing_enum_ids = load_existing_enum_ids(str(carddb_cs_path))
    print(f"Found {len(existing_card_ids)} existing cards in _carddb.txt")
    print(f"Found {len(existing_enum_ids)} existing enums in CardDB.cs")
    
    # Find new cards
    new_card_count = sum(1 for c in cards if c.get("id") and c.get("id") not in existing_card_ids)
    new_enum_entries = generate_enum_additions(cards, existing_enum_ids)
    
    print(f"\n=== Summary ===")
    print(f"New cards to add to _carddb.txt: {new_card_count}")
    print(f"New enums to add to CardDB.cs: {len(new_enum_entries)}")
    
    if args.dry_run:
        print("\n[DRY RUN] No changes made.")
        if new_enum_entries[:20]:
            print("\nFirst 20 new enum entries:")
            for e in new_enum_entries[:20]:
                print(f"  {e},")
        return
    
    # Update _carddb.txt
    if new_card_count > 0:
        updated, existing = update_carddb_txt(cards, str(carddb_path), existing_card_ids)
        print(f"\n✓ Added {updated} new cards to _carddb.txt")
    
    # Output enum additions
    if new_enum_entries:
        enum_output_path = script_dir / "new_card_enums.txt"
        with open(enum_output_path, 'w', encoding='utf-8') as f:
            f.write("// Add these to CardDB.cs cardIDEnum:\n")
            for enum_name in new_enum_entries:
                f.write(f"            {enum_name},\n")
        print(f"✓ Wrote {len(new_enum_entries)} new enum entries to: {enum_output_path}")
        print("  (Copy these into CardDB.cs cardIDEnum section)")


if __name__ == "__main__":
    main()
