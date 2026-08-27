import yfinance as yf
ticker = "ZENSARTECH.NS"
print(f"Fetching {ticker}...")
hist = yf.Ticker(ticker).history(period="3mo")
print(len(hist))
