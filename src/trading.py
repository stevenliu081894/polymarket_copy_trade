import os
import pmxt
from dotenv import load_dotenv
from typing import Dict, Any
from py_clob_client.async_client import AsyncClobClient
from py_clob_client.clob_types import OrderArgs, OrderType, PostOrdersArgs
from py_clob_client.order_builder.constants import BUY, SELL

load_dotenv()

class TradingModule:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.copy_percentage = config.get("copy_percentage", 1.0)
        
        print("Connecting to Polymarket...")

        self.poly = AsyncClobClient(
            "https://clob.polymarket.com",
            key=os.getenv("POLYMARKET_PRIVATE_KEY"),
            chain_id=137,
            signature_type=1,
            funder=os.getenv("POLYMARKET_PROXY_ADDRESS")
        )


        print("Connected.")

    async def get_asset_ids_for_market(self, identifier: str):
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://gamma-api.polymarket.com/markets",
                params={"slug": identifier},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                if resp.status != 200:
                    logging.warning("Market lookup failed: %s", identifier)
                    return None, None

                markets = await resp.json()
                if not markets:
                    return None, None

                market = markets[0]

                condition_id = market.get("conditionId")
                if not condition_id:
                    logging.warning("No conditionId for %s", identifier)
                    return None, None

                token_str = market.get("clobTokenIds", "[]")

                try:
                    asset_ids = json.loads(token_str)
                    if isinstance(asset_ids, list) and len(asset_ids) >= 2:
                        return asset_ids, condition_id
                except Exception:
                    pass

                logging.warning("No valid asset ids for %s", identifier)
                return None, None

    async def execute_copy_trade(self, trade_change: Dict[str, Any]):
        """
        Executes a copy trade based on a detected change in someone else's positions.
        """
        try:
            side = trade_change['type'].upper() # 'buy' or 'sell'
            asset_id = trade_change['asset']
            original_size = float(trade_change['size'])
            slug = trade_change.get('slug')
            
            # Calculate our size based on the percentage config
            our_size = round(original_size * self.copy_percentage, 2)
            
            if our_size <= 0:
                print(f"Skipping trade: calculated size {our_size} is too small.")
                return

            # Find market ID from slug if not provided (though asset_id/outcome_id is what's needed for order)
            # The positions API gives us the asset (outcome_id). 
            # We still need the market_id for the pmxt create_order call.
            
            # markets = self.poly.fetch_markets(slug=slug)
            # if not markets:
            #     print(f"Market not found for slug: {slug}")
            #     return
            # market_id = markets[0].market_id

            print(f"Copying {side} for {slug}: {our_size} shares")
            
            if not self.config.get("trading_enabled", False):
                print("Trading disabled in config. Dry run only.")
                return

            order_args = OrderArgs(
                token_id = asset_id,
                side=BUY if side == "BUY" else SELL,
                price=0.99 if side == "BUY" else 0.01,
                size=our_size
            )

            resp = await self.poly.post_order(
                        await self.poly.create_order(order_args)
                    )


            
            print(f"Success! Order ID: {resp}")
            return resp

        except Exception as e:
            print(f"Failed to execute copy trade: {e}")
