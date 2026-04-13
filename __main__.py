import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from server import main
import asyncio

asyncio.run(main())
