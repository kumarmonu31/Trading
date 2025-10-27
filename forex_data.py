from Test import download_ohlc

# Get last 10 days of USD/INR forex data at 5-minute intervals
JPY = "USDJPY=X"
EURO = "EURUSD=X"
df, _ = download_ohlc(EURO, period="10d", interval="5m")

print(df.head())
