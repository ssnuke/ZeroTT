import os
import upstox_client
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()


def test_history_depth():
    access_token = os.getenv("UPSTOX_ACCESS_TOKEN")
    configuration = upstox_client.Configuration()
    configuration.access_token = access_token
    api_instance = upstox_client.HistoryApi(upstox_client.ApiClient(configuration))

    symbol = "NSE_INDEX|Nifty 50"
    interval = "1minute"

    # Try fetching data from 6 months ago (August 2025 roughly)
    six_months_ago = datetime.now() - timedelta(days=180)
    to_date = six_months_ago.strftime('%Y-%m-%d')
    from_date = (six_months_ago - timedelta(days=5)).strftime('%Y-%m-%d')

    print(f"Testing history from {from_date} to {to_date}...")
    try:
        api_response = api_instance.get_historical_candle_data1(symbol, interval, to_date, from_date, api_version='2.0')
        if api_response.data and api_response.data.candles:
            print(f"SUCCESS: Fetched {len(api_response.data.candles)} candles.")
            return True
        print("FAILED: No data returned.")
        return False
    except Exception as e:
        print(f"ERROR: {e}")
        return False


if __name__ == "__main__":
    test_history_depth()
