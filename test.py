
from datetime import timedelta, datetime, timezone

# print(datetime.now().strftime("%Y_%m_%d"))

# now = datetime.now(timezone.utc)

# monday = now.date() - timedelta(days=now.weekday())

# cutoff = datetime.combine(
#     monday,
#     datetime.min.time(),
#     tzinfo=timezone.utc
# ).isoformat()
# print(cutoff)

# current_date = datetime.now()
# print(type(current_date), current_date)

# week_ago_day = current_date - timedelta(days=7)
# print(week_ago_day)

# zero_current = week_ago_day.min.time()
# print(zero_current)

# combined = datetime.combine(
#     week_ago_day,
#     zero_current
# ).isoformat()
# print(type(combined), combined)
d = datetime.now()
print(d)

d = datetime.now(timezone.utc)
print(d)