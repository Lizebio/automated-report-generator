"""
Generates a realistic sales sample dataset to demo the report generator.
"""
import pandas as pd, numpy as np, random
from datetime import date, timedelta

np.random.seed(1)
random.seed(1)
N = 500

regions   = ["Dublin","Cork","Galway","Limerick","Waterford"]
products  = ["SaaS Basic","SaaS Pro","SaaS Enterprise","Consulting","Support Package"]
reps      = ["Alice B.","Tom K.","Sara M.","Declan F.","Niamh R.","Cian O."]
channels  = ["Direct","Partner","Inbound","Outbound"]

records = []
start = date(2024, 1, 1)
for i in range(N):
    product  = random.choice(products)
    base     = {"SaaS Basic":4500,"SaaS Pro":12000,"SaaS Enterprise":45000,
                "Consulting":8000,"Support Package":2500}[product]
    revenue  = max(500, int(np.random.normal(base, base*0.25)))
    discount = round(random.uniform(0, 0.25), 2)
    net_rev  = int(revenue * (1 - discount))
    days_to_close = max(1, int(np.random.exponential(30)))
    won      = int(random.random() < 0.62)
    records.append({
        "deal_id":       f"D{i+1:04d}",
        "date":          (start + timedelta(days=random.randint(0,364))).isoformat(),
        "rep":           random.choice(reps),
        "region":        random.choice(regions),
        "product":       product,
        "channel":       random.choice(channels),
        "revenue_eur":   revenue,
        "discount_pct":  discount,
        "net_revenue":   net_rev,
        "days_to_close": days_to_close,
        "won":           won,
    })

df = pd.DataFrame(records)
df.to_csv("sample_data/sales_data.csv", index=False)
print(f"Generated {len(df)} rows -> sample_data/sales_data.csv")
