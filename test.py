import time
from datetime import timedelta, datetime


# current_date = time.strftime("%Y_%m_%d"
current_date = datetime.now()
one_week_ago = current_date - timedelta(days=7)

print(current_date, one_week_ago)