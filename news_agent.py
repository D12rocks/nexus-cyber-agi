import feedparser
import urllib.parse
import json

# --- SETTINGS ---
WATCHLIST = ["RVNL", "Zomato", "Tata Steel", "Yes Bank", "Vodafone Idea"]

def fetch_latest_news(company_name):
    """Fetches the latest headlines for a company using Google News RSS."""
    # URL encode the company name for the search query
    query = urllib.parse.quote(f"{company_name} stock India")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
    
    feed = feedparser.parse(url)
    headlines = []
    
    # Grab the top 5 most recent headlines
    for entry in feed.entries[:5]:
        headlines.append(entry.title)
        
    return headlines

def analyze_sentiment_with_llm(company, headlines):
    """
    Simulates sending data to an LLM (Local or Cloud API) to get a strict JSON response.
    In a live environment, you replace the mock logic below with an actual request 
    to your LLM endpoint (e.g., your local API running on port 11434 or an external API).
    """
    
    prompt = f"""
    You are an expert quantitative analyst. Analyze the following recent news headlines for {company}.
    Determine the short-term intraday sentiment.
    
    Headlines:
    {headlines}
    
    Return ONLY a JSON object in this exact format:
    {{"intent": "BULLISH" | "BEARISH" | "NEUTRAL", "confidence_score": 0.0 to 1.0, "reasoning": "Brief 1-sentence explanation"}}
    """
    
    # ---------------------------------------------------------
    # ⚠️ LLM INTEGRATION POINT
    # Here is where you send the 'prompt' to your AI model.
    # For now, we will build a mock scoring logic so you can test the pipeline.
    # ---------------------------------------------------------
    
    news_text = " ".join(headlines).lower()
    
    # Mock NLP Logic (Replace with real LLM call)
    if any(word in news_text for word in ["order", "profit", "surge", "growth", "buy", "target"]):
        return {"intent": "BULLISH", "confidence_score": 0.85, "reasoning": "Positive catalysts detected in recent headlines."}
    elif any(word in news_text for word in ["loss", "fall", "sell", "downgrade", "crash"]):
        return {"intent": "BEARISH", "confidence_score": 0.75, "reasoning": "Negative catalysts or downgrades detected."}
    else:
        return {"intent": "NEUTRAL", "confidence_score": 0.50, "reasoning": "No strong directional catalysts found."}

# --- AGENT EXECUTION ---
if __name__ == "__main__":
    print("🧠 Initiating Agentic News Research...\n")
    
    research_report = {}
    
    for stock in WATCHLIST:
        print(f"🔍 Scanning news for {stock}...")
        recent_news = fetch_latest_news(stock)
        
        if recent_news:
            analysis = analyze_sentiment_with_llm(stock, recent_news)
            research_report[stock] = analysis
            
            print(f"   ➤ Intent: {analysis['intent']} (Confidence: {analysis['confidence_score']})")
            print(f"   ➤ Reasoning: {analysis['reasoning']}\n")
        else:
            print(f"   ➤ No recent news found.\n")
            
    # Save the report for the Commander to read
    with open("agent_research.json", "w") as f:
        json.dump(research_report, f, indent=4)
        
    print("✅ Research complete. Report saved to agent_research.json")