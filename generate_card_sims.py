#!/usr/bin/env python3
"""
LLM-Powered Card Simulation Generator for Silverfish AI

Generates Sim_*.cs files for cards that need special effect handling.
Uses an OpenAI-compatible API to generate C# code from card text.

Usage:
    python generate_card_sims.py [--cards cards.json] [--endpoint URL] [--model MODEL]
"""

import json
import re
import os
import argparse
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, List, Optional
import time
import concurrent.futures

# Keywords that indicate a card needs simulation code
EFFECT_KEYWORDS = [
    "battlecry", "deathrattle", "taunt", "charge", "divine shield",
    "stealth", "windfury", "spell damage", "overload", "combo",
    "choose one", "inspire", "discover", "adapt", "lifesteal",
    "rush", "echo", "magnetic", "overkill", "reborn", "invoke",
    "outcast", "corrupt", "frenzy", "tradeable", "honorable kill",
    "colossal", "dredge", "infuse", "forge", "excavate", "titan"
]

# Template for simulation class
SIM_TEMPLATE = '''namespace OpenAI
{{
    public class Sim_{card_id} : SimTemplate
    {{
{methods}
    }}
}}
'''

# Template for battlecry method
BATTLECRY_TEMPLATE = '''        // {card_name}: {card_text}
        public override void getBattlecryEffect(Playfield p, Minion own, Minion target, int choice)
        {{
{code}
        }}
'''

# Template for deathrattle method
DEATHRATTLE_TEMPLATE = '''        // {card_name}: {card_text}
        public override void onDeathrattle(Playfield p, Minion m)
        {{
{code}
        }}
'''

# Template for damage trigger (Frenzy, Honorable Kill, etc.)
DAMAGE_TRIGGER_TEMPLATE = '''        // {card_name}: {card_text}
        public override void onMinionGotDmgTrigger(Playfield p, Minion triggerMinion, int damage)
        {{
{code}
        }}
'''

# Template for combo
COMBO_TEMPLATE = '''        // {card_name}: {card_text}
        public override void getBattlecryEffect(Playfield p, Minion own, Minion target, int choice)
        {{
            // Combo: check if another card was played this turn
            if (p.cardsPlayedThisTurn > 0)
            {{
{code}
            }}
        }}
'''

# Template for inspire
INSPIRE_TEMPLATE = '''        // {card_name}: {card_text}
        public override void onInspire(Playfield p, Minion m)
        {{
{code}
        }}
'''

# Template for trigger method
TRIGGER_TEMPLATE = '''        // {card_name}: {card_text}
        public override void onMinionWasSummoned(Playfield p, Minion triggerMinion, Minion summonedMinion)
        {{
{code}
        }}
'''

# Template for turn end trigger
TURN_END_TEMPLATE = '''        // {card_name}: {card_text}
        public override void onTurnEndsTrigger(Playfield p, Minion triggerMinion, bool turnEndOfOwner)
        {{
            if (turnEndOfOwner)
            {{
{code}
            }}
        }}
'''

# Template for aura/continuous effect
AURA_TEMPLATE = '''        // {card_name}: {card_text}
        public override void onAuraStarts(Playfield p, Minion m)
        {{
{code}
        }}
        
        public override void onAuraEnds(Playfield p, Minion m)
        {{
            // TODO: Remove aura effect
        }}
'''


def load_cards(json_path: str) -> List[Dict]:
    """Load cards from JSON file."""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def needs_simulation(card: Dict) -> bool:
    """Check if a card needs custom simulation code."""
    text = card.get("text", "").lower()
    mechanics = [m.lower() for m in card.get("mechanics", [])]
    
    # Check for effect keywords
    for keyword in EFFECT_KEYWORDS:
        if keyword in text or keyword.replace(" ", "_") in mechanics:
            return True
    
    return False


def get_existing_sims(cards_dir: str) -> set:
    """Get list of card IDs that already have simulation files."""
    existing = set()
    if not os.path.exists(cards_dir):
        return existing
    
    for filename in os.listdir(cards_dir):
        if filename.startswith("Sim_") and filename.endswith(".cs"):
            # Extract card ID from filename
            card_id = filename[4:-3]  # Remove "Sim_" and ".cs"
            existing.add(card_id)
    
    return existing


def sanitize_card_id(card_id: str) -> str:
    """Sanitize card ID for use in C# class name."""
    return re.sub(r'[^A-Za-z0-9_]', '_', card_id)


def call_llm(endpoint: str, model: str, prompt: str, api_key: str = "", timeout: int = 60) -> Optional[str]:
    """Call OpenAI-compatible API to generate code."""
    headers = {
        "Content-Type": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    
    data = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": """You are a C# code generator for a Hearthstone bot AI called Silverfish.
Generate ONLY the method body code (no method signature, no curly braces for the method).

CRITICAL API RULES:
- To BUFF attack: m.Angr += X (NOT p.minionGetDamageOrHeal)
- To BUFF health: m.Hp += X; m.maxHp += X
- To DEAL DAMAGE: p.minionGetDamageOrHeal(target, damage)
- To HEAL: p.minionGetDamageOrHeal(target, -healAmount)
- To FREEZE: target.frozen = true
- To give TAUNT: m.taunt = true (lowercase)
- To give DIVINE SHIELD: m.divineshield = true (lowercase)
- To give WINDFURY: m.windfury = true (lowercase)
- To give CHARGE: m.charge = 1; m.Ready = true
- To SUMMON: p.callKid(CardDB.cardIDEnum.CARD_ID, zonepos, true)
- To DRAW: p.drawACard(CardDB.cardName.unknown, own.own, true)
- Random minion: p.getRandomMinion(ownMinions, isMob)

VARIABLES BY METHOD:
- getBattlecryEffect: p (Playfield), own (this minion), target, choice
- onDeathrattle: p (Playfield), m (dying minion)
- onAuraStarts/onAuraEnds: p (Playfield), m (this minion)
- onInspire: p (Playfield), m (this minion)
- onCardPlay (spells): p (Playfield), ownplay (bool), target, choice

COLLECTIONS:
- p.ownMinions, p.enemyMinions = List<Minion>
- p.owncards = List<Handmanager.Handcard> (hand cards)
- Handmanager.Handcard has: .card (CardDB.Card), .manacost (int)

Keep code simple. Indent with 12 spaces. Output ONLY code, no explanations."""
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.1,
        "max_tokens": 600
    }
    
    retry_count = 0
    max_retries = 3
    
    while retry_count < max_retries:
        try:
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(data).encode('utf-8'),
                headers=headers,
                method='POST'
            )
            
            with urllib.request.urlopen(req, timeout=timeout) as response:
                result = json.loads(response.read().decode('utf-8'))
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                # Clean up the response - remove markdown code blocks if present
                content = content.strip()
                if content.startswith("```"):
                    lines = content.split("\n")
                    content = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
                return content.strip()
        
        except urllib.error.HTTPError as e:
            if hasattr(e, 'code') and e.code == 429:
                print(f"  Rate limited, retrying... ({retry_count+1}/{max_retries})")
                time.sleep(2 * (retry_count + 1))
                retry_count += 1
                continue
            print(f"  LLM API error: {e}")
            return None
        except Exception as e:
            print(f"  LLM error: {e}")
            return None
            
    return None


def generate_stub_code(card: Dict) -> str:
    """Generate stub code when LLM is unavailable."""
    text = card.get("text", "").replace("\n", " ")
    return f'            // TODO: Implement effect\n            // Card text: {text}\n'


def call_llm_for_effect(card: Dict, effect_type: str, endpoint: str, model: str, api_key: str, use_llm: bool, context_vars: str = "") -> str:
    """Generate code for a specific effect type using LLM."""
    if not use_llm:
        return generate_stub_code(card)
    
    card_name = card.get("name", "Unknown")
    card_text = card.get("text", "").replace("<b>", "").replace("</b>", "")
    card_text = re.sub(r'<[^>]+>', '', card_text)  # Strip HTML
    
    prompt = f"""Generate C# code for Hearthstone card {effect_type} effect:
Card: {card_name}
Full Text: {card_text}
Cost: {card.get('cost', 0)}, Attack: {card.get('attack', 0)}, Health: {card.get('health', 0)}
Type: {card.get('type', 'MINION')}

Available variables:
{context_vars}

Common Types:
- p.owncards is List<Handmanager.Handcard>
- Handmanager.Handcard has properties: card (CardDB.Card), manacost (int), entity (int)
- CardDB.Card has properties: cost, Attack, Health, race, type (CardDB.cardtype)
- p is Playfield

Generate ONLY the method body code (indented with 12 spaces). No method signature."""
    
    code = call_llm(endpoint, model, prompt, api_key)
    if not code:
        return generate_stub_code(card)
    
    # Ensure proper indentation
    lines = code.split('\n')
    indented_lines = []
    for line in lines:
        stripped = line.lstrip()
        if stripped:
            indented_lines.append('            ' + stripped)
        else:
            indented_lines.append('')
    return '\n'.join(indented_lines)


def generate_sim_file(card: Dict, endpoint: str, model: str, api_key: str, use_llm: bool = True) -> str:
    """Generate a complete Sim_*.cs file for a card."""
    card_id = sanitize_card_id(card.get("id", ""))
    card_name = card.get("name", "Unknown")
    card_text = card.get("text", "").replace("<b>", "").replace("</b>", "")
    card_text = re.sub(r'<[^>]+>', '', card_text)  # Strip HTML
    card_text_oneline = card_text.replace('\n', ' ')
    
    mechanics = [m.lower() for m in card.get("mechanics", [])]
    text_lower = card_text.lower()
    
    methods = []
    
    # Battlecry
    if "battlecry" in mechanics or "battlecry" in text_lower:
        ctx = "- p: Playfield\n- own: this minion\n- target: target minion (can be null)\n- choice: choice index (for Choose One)"
        code = call_llm_for_effect(card, "Battlecry", endpoint, model, api_key, use_llm, ctx)
        methods.append(BATTLECRY_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # Combo (alternative to battlecry)
    elif "combo" in mechanics or "combo" in text_lower:
        ctx = "- p: Playfield\n- own: this minion\n- target: target minion (can be null)"
        code = call_llm_for_effect(card, "Combo", endpoint, model, api_key, use_llm, ctx)
        methods.append(COMBO_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # Deathrattle
    if "deathrattle" in mechanics or "deathrattle" in text_lower:
        ctx = "- p: Playfield\n- m: this minion (dying)"
        code = call_llm_for_effect(card, "Deathrattle", endpoint, model, api_key, use_llm, ctx)
        methods.append(DEATHRATTLE_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # Frenzy (triggers when damaged)
    if "frenzy" in mechanics or "frenzy" in text_lower:
        ctx = "- p: Playfield\n- triggerMinion: this minion (damaged)\n- damage: amount of damage taken"
        code = call_llm_for_effect(card, "Frenzy (triggers once when minion survives damage)", endpoint, model, api_key, use_llm, ctx)
        methods.append(DAMAGE_TRIGGER_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # Honorable Kill (triggers when this kills a minion with exact damage)
    if "honorable_kill" in mechanics or "honorable kill" in text_lower:
        ctx = "- p: Playfield\n- triggerMinion: this minion (attacker)\n- damage: damage dealt (fatal exact)"
        code = call_llm_for_effect(card, "Honorable Kill (triggers when this minion kills with exact damage)", endpoint, model, api_key, use_llm, ctx)
        methods.append(DAMAGE_TRIGGER_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # Inspire
    if "inspire" in mechanics or "inspire" in text_lower:
        ctx = "- p: Playfield\n- m: this minion"
        code = call_llm_for_effect(card, "Inspire (triggers when you use your Hero Power)", endpoint, model, api_key, use_llm, ctx)
        methods.append(INSPIRE_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # End of turn triggers
    if "at the end of your turn" in text_lower or "end of turn" in text_lower:
        ctx = "- p: Playfield\n- triggerMinion: this minion\n- turnEndOfOwner: true if it's the owner's turn end"
        code = call_llm_for_effect(card, "End of Turn trigger", endpoint, model, api_key, use_llm, ctx)
        methods.append(TURN_END_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # Aura effects
    if "aura" in mechanics or ("your " in text_lower and ("have" in text_lower or "get" in text_lower or "gain" in text_lower) and "battlecry" not in text_lower):
        if not any("Battlecry" in m or "Deathrattle" in m for m in methods):
            ctx = "- p: Playfield\n- m: this minion"
            code = call_llm_for_effect(card, "Aura (continuous effect while this minion is alive)", endpoint, model, api_key, use_llm, ctx)
            methods.append(AURA_TEMPLATE.format(
                card_name=card_name,
                card_text=card_text_oneline,
                code=code
            ))
    
    # Trigger effects (when summoned, etc.)
    if "trigger_visual" in mechanics and not methods:
        ctx = "- p: Playfield\n- triggerMinion: this minion\n- summonedMinion: the other minion summoned"
        code = call_llm_for_effect(card, "Trigger (when something happens)", endpoint, model, api_key, use_llm, ctx)
        methods.append(TRIGGER_TEMPLATE.format(
            card_name=card_name,
            card_text=card_text_oneline,
            code=code
        ))
    
    # If no specific methods, try to use LLM to figure out what it needs
    if not methods:
        card_type = card.get("type", "MINION")
        
        if card_type == "SPELL":
            # For spells, put logic in onCardPlay
            ctx = "- p: Playfield\n- own: this spell (card)\n- target: target minion/hero\n- choice: choice index"
            code = call_llm_for_effect(card, "Spell Cast Effect", endpoint, model, api_key, use_llm, ctx)
            methods.append(f'''        // {card_name}: {card_text_oneline}
        public override void onCardPlay(Playfield p, bool ownplay, Minion target, int choice)
        {{
{code}
        }}
''')
        elif card_type == "ENCHANTMENT":
            # For enchantments, usually onAuraStarts (buffs)
            ctx = "- p: Playfield\n- m: the minion holding this enchantment"
            code = call_llm_for_effect(card, "Enchantment Effect (stats/keywords)", endpoint, model, api_key, use_llm, ctx)
            methods.append(f'''        // {card_name}: {card_text_oneline}
        public override void onAuraStarts(Playfield p, Minion m)
        {{
{code}
        }}
        
        public override void onAuraEnds(Playfield p, Minion m)
        {{
            // TODO: Remove effect
        }}
''')
        else:
            # Fallback for Minions/Weapons -> Battlecry is safe default or just generic comment
            ctx = "- p: Playfield\n- own: this minion\n- target: target minion (can be null)"
            code = call_llm_for_effect(card, "Card Effect (Battlecry/Trigger)", endpoint, model, api_key, use_llm, ctx)
            methods.append(f'''        // {card_name}: {card_text_oneline}
        // Effect type could not be auto-detected - placing in Battlecry as generic fallback
        public override void getBattlecryEffect(Playfield p, Minion own, Minion target, int choice)
        {{
{code}
        }}
''')
    
    return SIM_TEMPLATE.format(
        card_id=card_id,
        methods='\n'.join(methods)
    )

def process_single_card(card, index, total, args, output_dir):
    """Process a single card for threading."""
    card_id = sanitize_card_id(card.get("id", ""))
    card_name = card.get("name", "Unknown")
    
    try:
        content = generate_sim_file(
            card,
            args.endpoint,
            args.model,
            args.api_key,
            use_llm=not args.no_llm
        )
        
        output_path = output_dir / f"Sim_{card_id}.cs"
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
            
        print(f"[{index}/{total}] Generated Sim_{card_id}.cs")
        return True
    
    except Exception as e:
        print(f"  Error {card_id}: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description='Generate Silverfish card simulation files using LLM')
    parser.add_argument('--cards', default='cards.json', help='Path to cards.json')
    parser.add_argument('--output-dir', default='OpenAI/OpenAI/Cards', help='Output directory for Sim_*.cs files')
    parser.add_argument('--endpoint', default='http://localhost:11434/v1/chat/completions', help='LLM API endpoint')
    parser.add_argument('--model', default='llama3', help='Model name')
    parser.add_argument('--api-key', default='', help='API key (optional for local)')
    parser.add_argument('--no-llm', action='store_true', help='Generate stubs without LLM')
    parser.add_argument('--limit', type=int, default=10, help='Max cards to process (0=all)')
    parser.add_argument('--collectible-only', action='store_true', help='Only process collectible cards')
    parser.add_argument('--dry-run', action='store_true', help='Show what would be generated')
    parser.add_argument('--threads', type=int, default=5, help='Number of threads for parallel processing')
    parser.add_argument('--force', action='store_true', help='Overwrite existing files')
    
    args = parser.parse_args()
    
    script_dir = Path(__file__).parent
    cards_path = script_dir / args.cards
    output_dir = script_dir / args.output_dir
    
    print(f"Loading cards from: {cards_path}")
    cards = load_cards(str(cards_path))
    print(f"Loaded {len(cards)} cards")
    
    # Filter cards
    if args.collectible_only:
        cards = [c for c in cards if c.get("collectible")]
        print(f"Filtered to {len(cards)} collectible cards")
    
    # Get existing simulations
    existing_sims = get_existing_sims(str(output_dir))
    print(f"Found {len(existing_sims)} existing Sim_*.cs files")
    
    # Find cards needing simulation
    cards_needing_sim = []
    for card in cards:
        card_id = card.get("id", "")
        if not card_id:
            continue
        
        sanitized_id = sanitize_card_id(card_id)
        if not args.force and sanitized_id in existing_sims:
            continue
        
        if needs_simulation(card):
            cards_needing_sim.append(card)
    
    print(f"Cards needing new simulation files: {len(cards_needing_sim)}")
    
    if args.limit > 0:
        cards_needing_sim = cards_needing_sim[:args.limit]
        print(f"Limited to {len(cards_needing_sim)} cards")
    
    if args.dry_run:
        print("\n[DRY RUN] Would generate files for:")
        for card in cards_needing_sim[:20]:
            print(f"  Sim_{sanitize_card_id(card.get('id', ''))}.cs - {card.get('name', 'Unknown')}")
        return
    
    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate simulation files
    generated = 0
    total_cards = len(cards_needing_sim)
    print(f"Starting parallel generation with {args.threads} threads...")
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.threads) as executor:
        future_to_card = {
            executor.submit(process_single_card, card, i+1, total_cards, args, output_dir): card 
            for i, card in enumerate(cards_needing_sim)
        }
        
        for future in concurrent.futures.as_completed(future_to_card):
            if future.result():
                generated += 1
                
    print(f"\n✓ Generated {generated} simulation files in {output_dir}")


if __name__ == "__main__":
    main()
