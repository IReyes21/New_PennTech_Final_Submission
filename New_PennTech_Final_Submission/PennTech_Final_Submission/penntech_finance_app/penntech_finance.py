"""PennTech Finance - start here.

    python penntech_finance.py          run the website at http://127.0.0.1:5000
    python penntech_finance.py --demo   offline text demo of the idea finder
    gunicorn penntech_finance:app       production server

The code lives in the penntech/ package (one module per job) and the page in web/.
"""
import os
import sys

from penntech.app import app  # noqa: F401  (gunicorn looks for penntech_finance:app)

if __name__ == "__main__":
    if "--demo" in sys.argv:
        from penntech.demo import demo
        demo()
    else:
        app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")))
