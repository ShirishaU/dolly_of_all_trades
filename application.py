"""
Elastic Beanstalk entry point.
EB looks for `application` object in application.py at the root.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from dashboard.app import app as application  # noqa: F401

if __name__ == "__main__":
    application.run()
