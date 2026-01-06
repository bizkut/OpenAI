
import os

def main():
    carddb_path = "OpenAI/OpenAI/Ai/CardDB.cs"
    enums_path = "new_card_enums.txt"
    
    # Read new enums
    with open(enums_path, 'r') as f:
        # Skip the comment line
        new_enums = [line for line in f.readlines() if not line.strip().startswith("//")]
    
    # Read CardDB.cs
    with open(carddb_path, 'r') as f:
        lines = f.readlines()
    
    # Find insertion point (before the closing brace of cardIDEnum)
    insert_idx = -1
    for i, line in enumerate(lines):
        if "XXX_999_Crash," in line:
            insert_idx = i + 1
            break
            
    if insert_idx == -1:
        print("Could not find insertion point (XXX_999_Crash)")
        return

    # Create backup
    os.rename(carddb_path, carddb_path + ".bak")
    
    # Write merged file
    with open(carddb_path, 'w') as f:
        # Write everything up to insertion point
        f.writelines(lines[:insert_idx])
        
        # Write new enums
        f.writelines(new_enums)
        
        # Write the rest
        f.writelines(lines[insert_idx:])
        
    print(f"Successfully added {len(new_enums)} enums to {carddb_path}")

if __name__ == "__main__":
    main()
