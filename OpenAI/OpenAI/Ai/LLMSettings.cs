using System;
using System.IO;

namespace OpenAI
{
    public class LLMSettings
    {
        private static LLMSettings _instance;
        public static LLMSettings Instance => _instance ?? (_instance = new LLMSettings());

        // API Configuration
        public string Endpoint { get; set; } = "http://localhost:11434/v1/chat/completions";
        public string Model { get; set; } = "llama3";
        public string ApiKey { get; set; } = "";
        public int TimeoutMs { get; set; } = 10000;

        // Feature Toggles
        public bool Enabled { get; set; } = true;
        public bool UseLLMForMulligan { get; set; } = true;
        public bool UseLLMForDiscover { get; set; } = true;
        public bool UseLLMForComplexTurns { get; set; } = false;
        public bool UseLLMForLethalCheck { get; set; } = false;

        // Thresholds
        public int ComplexTurnMinions { get; set; } = 4; // Use LLM when board has 4+ minions
        public int ComplexTurnCards { get; set; } = 5;   // Use LLM when hand has 5+ playable cards

        // Logging
        public bool LogPrompts { get; set; } = true;
        public bool LogResponses { get; set; } = true;

        private LLMSettings()
        {
            LoadSettings();
        }

        public void LoadSettings()
        {
            string path = Path.Combine(Settings.Instance.path, "_llm.txt");

            if (!File.Exists(path))
            {
                // Create default config file
                SaveSettings();
                Helpfunctions.Instance.ErrorLog("[LLM] Created default config at: " + path);
                return;
            }

            try
            {
                string[] lines = File.ReadAllLines(path);
                foreach (string line in lines)
                {
                    if (string.IsNullOrWhiteSpace(line) || line.StartsWith("#"))
                        continue;

                    string[] parts = line.Split(new[] { '=' }, 2);
                    if (parts.Length != 2)
                        continue;

                    string key = parts[0].Trim().ToLower();
                    string value = parts[1].Trim();

                    switch (key)
                    {
                        case "endpoint":
                            Endpoint = value;
                            break;
                        case "model":
                            Model = value;
                            break;
                        case "apikey":
                            ApiKey = value;
                            break;
                        case "timeout":
                            int.TryParse(value, out int timeout);
                            TimeoutMs = timeout > 0 ? timeout : 10000;
                            break;
                        case "enabled":
                            Enabled = value.ToLower() == "true" || value == "1";
                            break;
                        case "usellmformulligan":
                            UseLLMForMulligan = value.ToLower() == "true" || value == "1";
                            break;
                        case "usellmfordiscover":
                            UseLLMForDiscover = value.ToLower() == "true" || value == "1";
                            break;
                        case "usellmforcomplexturns":
                            UseLLMForComplexTurns = value.ToLower() == "true" || value == "1";
                            break;
                        case "usellmforlethalcheck":
                            UseLLMForLethalCheck = value.ToLower() == "true" || value == "1";
                            break;
                        case "complexturnminions":
                            int.TryParse(value, out int minions);
                            ComplexTurnMinions = minions > 0 ? minions : 4;
                            break;
                        case "complexturncards":
                            int.TryParse(value, out int cards);
                            ComplexTurnCards = cards > 0 ? cards : 5;
                            break;
                        case "logprompts":
                            LogPrompts = value.ToLower() == "true" || value == "1";
                            break;
                        case "logresponses":
                            LogResponses = value.ToLower() == "true" || value == "1";
                            break;
                    }
                }

                Helpfunctions.Instance.ErrorLog("[LLM] Loaded settings: endpoint=" + Endpoint + ", model=" + Model + ", enabled=" + Enabled);
            }
            catch (Exception ex)
            {
                Helpfunctions.Instance.ErrorLog("[LLM] Error loading settings: " + ex.Message);
            }
        }

        public void SaveSettings()
        {
            string path = Path.Combine(Settings.Instance.path, "_llm.txt");

            try
            {
                string content = @"# LLM Bridge Configuration for Silverfish AI
# Supports OpenAI-compatible APIs (OpenAI, Ollama, LocalAI, LM Studio, etc.)

# API Endpoint (OpenAI-compatible chat completions endpoint)
endpoint=" + Endpoint + @"

# Model name
model=" + Model + @"

# API Key (leave empty for local servers like Ollama)
apikey=" + ApiKey + @"

# Request timeout in milliseconds
timeout=" + TimeoutMs + @"

# Enable/disable LLM integration entirely
enabled=" + (Enabled ? "true" : "false") + @"

# Feature toggles - which decisions should use LLM
usellmformulligan=" + (UseLLMForMulligan ? "true" : "false") + @"
usellmfordiscover=" + (UseLLMForDiscover ? "true" : "false") + @"
usellmforcomplexturns=" + (UseLLMForComplexTurns ? "true" : "false") + @"
usellmforlethalcheck=" + (UseLLMForLethalCheck ? "true" : "false") + @"

# Complexity thresholds for when to invoke LLM
complexturnminions=" + ComplexTurnMinions + @"
complexturncards=" + ComplexTurnCards + @"

# Logging
logprompts=" + (LogPrompts ? "true" : "false") + @"
logresponses=" + (LogResponses ? "true" : "false") + @"
";

                File.WriteAllText(path, content);
            }
            catch (Exception ex)
            {
                Helpfunctions.Instance.ErrorLog("[LLM] Error saving settings: " + ex.Message);
            }
        }
    }
}
