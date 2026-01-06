using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;
using System.Threading.Tasks;

namespace OpenAI
{
    public class LLMBridge
    {
        private static LLMBridge _instance;
        public static LLMBridge Instance => _instance ?? (_instance = new LLMBridge());

        private LLMSettings settings => LLMSettings.Instance;

        private LLMBridge() { }

        #region Public API

        /// <summary>
        /// Get mulligan advice from LLM
        /// </summary>
        public List<int> GetMulliganAdvice(List<Mulligan.CardIDEntity> cards, string ownHero, string enemyHero, bool hasCoin)
        {
            if (!settings.Enabled || !settings.UseLLMForMulligan)
                return null;

            try
            {
                string prompt = BuildMulliganPrompt(cards, ownHero, enemyHero, hasCoin);
                string response = CallLLM(prompt);
                return ParseMulliganResponse(response, cards);
            }
            catch (Exception ex)
            {
                Helpfunctions.Instance.ErrorLog("[LLM] Mulligan error: " + ex.Message);
                return null;
            }
        }

        /// <summary>
        /// Get discover/tracking choice from LLM
        /// </summary>
        public int GetDiscoverChoice(List<string> cardNames, Playfield state)
        {
            if (!settings.Enabled || !settings.UseLLMForDiscover)
                return -1;

            try
            {
                string prompt = BuildDiscoverPrompt(cardNames, state);
                string response = CallLLM(prompt);
                return ParseDiscoverResponse(response, cardNames.Count);
            }
            catch (Exception ex)
            {
                Helpfunctions.Instance.ErrorLog("[LLM] Discover error: " + ex.Message);
                return -1;
            }
        }

        /// <summary>
        /// Get strategic move recommendation for complex board states
        /// </summary>
        public Action GetStrategicMove(Playfield state, List<Action> legalMoves)
        {
            if (!settings.Enabled || !settings.UseLLMForComplexTurns)
                return null;

            if (!IsComplexState(state))
                return null;

            try
            {
                string prompt = BuildMovePrompt(state, legalMoves);
                string response = CallLLM(prompt);
                return ParseMoveResponse(response, legalMoves);
            }
            catch (Exception ex)
            {
                Helpfunctions.Instance.ErrorLog("[LLM] Strategic move error: " + ex.Message);
                return null;
            }
        }

        /// <summary>
        /// Check if current state is complex enough to warrant LLM consultation
        /// </summary>
        public bool IsComplexState(Playfield state)
        {
            int totalMinions = state.ownMinions.Count + state.enemyMinions.Count;
            int playableCards = state.owncards.Count(c => c.canplayCard(state));

            return totalMinions >= settings.ComplexTurnMinions ||
                   playableCards >= settings.ComplexTurnCards;
        }

        #endregion

        #region Prompt Building

        private string BuildMulliganPrompt(List<Mulligan.CardIDEntity> cards, string ownHero, string enemyHero, bool hasCoin)
        {
            StringBuilder sb = new StringBuilder();

            sb.AppendLine("You are an expert Hearthstone player. Decide which cards to mulligan (throw away and redraw).");
            sb.AppendLine();
            sb.AppendLine("Your class: " + ownHero);
            sb.AppendLine("Opponent class: " + enemyHero);
            sb.AppendLine("Going " + (hasCoin ? "second (you have The Coin)" : "first"));
            sb.AppendLine();
            sb.AppendLine("Your starting hand:");

            for (int i = 0; i < cards.Count; i++)
            {
                var card = CardDB.Instance.getCardDataFromID(
                    CardDB.Instance.cardIdstringToEnum(cards[i].id));
                sb.AppendLine((i + 1) + ". " + card.name + " (" + card.cost + " mana) - " + GetCardDescription(card));
            }

            sb.AppendLine();
            sb.AppendLine("IMPORTANT: Respond with ONLY the numbers of cards to THROW AWAY, separated by commas.");
            sb.AppendLine("If keeping all cards, respond with: KEEP ALL");
            sb.AppendLine("Example responses: '1,3' or '2' or 'KEEP ALL'");

            return sb.ToString();
        }

        private string BuildDiscoverPrompt(List<string> cardNames, Playfield state)
        {
            StringBuilder sb = new StringBuilder();

            sb.AppendLine("You are an expert Hearthstone player. Choose the best Discover option.");
            sb.AppendLine();
            sb.AppendLine("Current mana: " + state.mana + "/" + state.ownMaxMana);
            sb.AppendLine("Your HP: " + state.ownHero.Hp + " | Enemy HP: " + state.enemyHero.Hp);
            sb.AppendLine("Your minions: " + state.ownMinions.Count + " | Enemy minions: " + state.enemyMinions.Count);
            sb.AppendLine();
            sb.AppendLine("Discover options:");

            for (int i = 0; i < cardNames.Count; i++)
            {
                sb.AppendLine((i + 1) + ". " + cardNames[i]);
            }

            sb.AppendLine();
            sb.AppendLine("IMPORTANT: Respond with ONLY the number of your choice (1, 2, or 3).");

            return sb.ToString();
        }

        private string BuildMovePrompt(Playfield state, List<Action> legalMoves)
        {
            StringBuilder sb = new StringBuilder();

            sb.AppendLine("You are an expert Hearthstone player. Choose the best action.");
            sb.AppendLine();

            // Game state
            sb.AppendLine("=== YOUR TURN ===");
            sb.AppendLine("Mana: " + state.mana + "/" + state.ownMaxMana);
            sb.AppendLine("Your HP: " + state.ownHero.Hp + (state.ownHero.armor > 0 ? " + " + state.ownHero.armor + " armor" : ""));
            sb.AppendLine("Enemy HP: " + state.enemyHero.Hp + (state.enemyHero.armor > 0 ? " + " + state.enemyHero.armor + " armor" : ""));
            sb.AppendLine();

            // Your board
            sb.AppendLine("YOUR BOARD:");
            if (state.ownMinions.Count == 0)
            {
                sb.AppendLine("  (empty)");
            }
            else
            {
                foreach (var m in state.ownMinions)
                {
                    string status = "";
                    if (m.Ready) status += "[CAN ATTACK] ";
                    if (m.taunt) status += "[TAUNT] ";
                    if (m.divineshild) status += "[DIVINE SHIELD] ";
                    if (m.frozen) status += "[FROZEN] ";
                    sb.AppendLine("  - " + m.name + " " + m.Angr + "/" + m.Hp + " " + status);
                }
            }
            sb.AppendLine();

            // Enemy board
            sb.AppendLine("ENEMY BOARD:");
            if (state.enemyMinions.Count == 0)
            {
                sb.AppendLine("  (empty)");
            }
            else
            {
                foreach (var m in state.enemyMinions)
                {
                    string status = "";
                    if (m.taunt) status += "[TAUNT] ";
                    if (m.divineshild) status += "[DIVINE SHIELD] ";
                    if (m.frozen) status += "[FROZEN] ";
                    sb.AppendLine("  - " + m.name + " " + m.Angr + "/" + m.Hp + " " + status);
                }
            }
            sb.AppendLine();

            // Your hand
            sb.AppendLine("YOUR HAND:");
            foreach (var c in state.owncards)
            {
                string playable = c.canplayCard(state) ? "[PLAYABLE]" : "[" + c.manacost + " mana]";
                sb.AppendLine("  - " + c.card.name + " " + playable);
            }
            sb.AppendLine();

            // Legal moves
            sb.AppendLine("LEGAL ACTIONS:");
            int moveNum = 1;
            foreach (var action in legalMoves.Take(20)) // Limit to 20 options for prompt size
            {
                sb.AppendLine(moveNum + ". " + ActionToString(action));
                moveNum++;
            }

            if (legalMoves.Count > 20)
            {
                sb.AppendLine("... and " + (legalMoves.Count - 20) + " more actions");
            }

            sb.AppendLine();
            sb.AppendLine("IMPORTANT: Respond with ONLY the number of the action you choose.");
            sb.AppendLine("Think about: lethal opportunities, efficient trades, tempo, and value.");

            return sb.ToString();
        }

        private string GetCardDescription(CardDB.Card card)
        {
            string desc = card.type.ToString();
            if (card.type == CardDB.cardtype.MOB)
            {
                desc = card.Attack + "/" + card.Health + " minion";
            }
            return desc;
        }

        private string ActionToString(Action action)
        {
            switch (action.actionType)
            {
                case ActionType.END_TURN:
                    return "End Turn";

                case ActionType.PLAY_CARD:
                    string target = action.target != null ? " -> " + action.target.name : "";
                    return "Play " + action.card.card.name + target;

                case ActionType.ATTACK_WITH_MINION:
                    return action.own.name + " attacks " + (action.target.isHero ? "enemy hero" : action.target.name);

                case ActionType.ATTACK_WITH_HERO:
                    return "Hero attacks " + (action.target.isHero ? "enemy hero" : action.target.name);

                case ActionType.USE_HERO_POWER:
                    string hpTarget = action.target != null ? " -> " + (action.target.isHero ? (action.target.own ? "self" : "enemy") : action.target.name) : "";
                    return "Use Hero Power" + hpTarget;

                default:
                    return action.actionType.ToString();
            }
        }

        #endregion

        #region LLM API Call

        private string CallLLM(string prompt)
        {
            if (settings.LogPrompts)
            {
                Helpfunctions.Instance.ErrorLog("[LLM] Prompt: " + prompt.Substring(0, Math.Min(200, prompt.Length)) + "...");
            }

            try
            {
                var request = (HttpWebRequest)WebRequest.Create(settings.Endpoint);
                request.Method = "POST";
                request.ContentType = "application/json";
                request.Timeout = settings.TimeoutMs;

                if (!string.IsNullOrEmpty(settings.ApiKey))
                {
                    request.Headers.Add("Authorization", "Bearer " + settings.ApiKey);
                }

                // Build request body
                string jsonBody = BuildRequestBody(prompt);
                byte[] bodyBytes = Encoding.UTF8.GetBytes(jsonBody);
                request.ContentLength = bodyBytes.Length;

                using (var stream = request.GetRequestStream())
                {
                    stream.Write(bodyBytes, 0, bodyBytes.Length);
                }

                using (var response = (HttpWebResponse)request.GetResponse())
                using (var reader = new StreamReader(response.GetResponseStream()))
                {
                    string responseText = reader.ReadToEnd();
                    string content = ParseResponseContent(responseText);

                    if (settings.LogResponses)
                    {
                        Helpfunctions.Instance.ErrorLog("[LLM] Response: " + content);
                    }

                    return content;
                }
            }
            catch (WebException ex)
            {
                Helpfunctions.Instance.ErrorLog("[LLM] API Error: " + ex.Message);
                throw;
            }
        }

        private string BuildRequestBody(string prompt)
        {
            // Simple JSON construction without external dependencies
            string escapedPrompt = prompt
                .Replace("\\", "\\\\")
                .Replace("\"", "\\\"")
                .Replace("\n", "\\n")
                .Replace("\r", "\\r")
                .Replace("\t", "\\t");

            return "{" +
                "\"model\":\"" + settings.Model + "\"," +
                "\"messages\":[" +
                    "{\"role\":\"system\",\"content\":\"You are an expert Hearthstone AI assistant. Be concise and respond with only the requested format.\"}," +
                    "{\"role\":\"user\",\"content\":\"" + escapedPrompt + "\"}" +
                "]," +
                "\"temperature\":0.3," +
                "\"max_tokens\":100" +
            "}";
        }

        private string ParseResponseContent(string jsonResponse)
        {
            // Simple JSON parsing without external dependencies
            // Looking for: "content": "..." in the response

            int contentIndex = jsonResponse.IndexOf("\"content\"");
            if (contentIndex == -1) return "";

            int colonIndex = jsonResponse.IndexOf(":", contentIndex);
            if (colonIndex == -1) return "";

            int startQuote = jsonResponse.IndexOf("\"", colonIndex + 1);
            if (startQuote == -1) return "";

            int endQuote = startQuote + 1;
            while (endQuote < jsonResponse.Length)
            {
                if (jsonResponse[endQuote] == '"' && jsonResponse[endQuote - 1] != '\\')
                    break;
                endQuote++;
            }

            string content = jsonResponse.Substring(startQuote + 1, endQuote - startQuote - 1);

            // Unescape
            content = content
                .Replace("\\n", "\n")
                .Replace("\\r", "\r")
                .Replace("\\t", "\t")
                .Replace("\\\"", "\"")
                .Replace("\\\\", "\\");

            return content.Trim();
        }

        #endregion

        #region Response Parsing

        private List<int> ParseMulliganResponse(string response, List<Mulligan.CardIDEntity> cards)
        {
            if (string.IsNullOrEmpty(response))
                return null;

            response = response.ToUpper().Trim();

            if (response.Contains("KEEP ALL") || response.Contains("KEEP EVERYTHING") || response == "0")
                return new List<int>(); // Keep all

            List<int> toMulligan = new List<int>();
            string[] parts = response.Split(new[] { ',', ' ', '\n' }, StringSplitOptions.RemoveEmptyEntries);

            foreach (string part in parts)
            {
                if (int.TryParse(part.Trim(), out int num))
                {
                    if (num >= 1 && num <= cards.Count)
                    {
                        toMulligan.Add(cards[num - 1].entityID);
                    }
                }
            }

            return toMulligan.Count > 0 ? toMulligan : null;
        }

        private int ParseDiscoverResponse(string response, int numChoices)
        {
            if (string.IsNullOrEmpty(response))
                return -1;

            // Extract first number from response
            foreach (char c in response)
            {
                if (char.IsDigit(c))
                {
                    int choice = c - '0';
                    if (choice >= 1 && choice <= numChoices)
                        return choice;
                }
            }

            return -1;
        }

        private Action ParseMoveResponse(string response, List<Action> legalMoves)
        {
            if (string.IsNullOrEmpty(response))
                return null;

            // Extract first number from response
            string numStr = "";
            foreach (char c in response)
            {
                if (char.IsDigit(c))
                    numStr += c;
                else if (numStr.Length > 0)
                    break;
            }

            if (int.TryParse(numStr, out int choice))
            {
                if (choice >= 1 && choice <= legalMoves.Count)
                    return legalMoves[choice - 1];
            }

            return null;
        }

        #endregion
    }
}
