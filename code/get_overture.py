import os, sys, time
import pyarrow.dataset as ds, pyarrow.fs as fs, pyarrow.compute as pc, pyarrow.parquet as pq
proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=proxy, connect_timeout=30, request_timeout=120)
theme, typ, out = sys.argv[1], sys.argv[2], sys.argv[3]
path = f"overturemaps-us-west-2/release/2026-11-18.0/theme={theme}/type={typ}/"
d = ds.dataset(path, filesystem=s3, format="parquet")
xmin, ymin, xmax, ymax = 4.72, 52.27, 5.08, 52.43
f = ((pc.field("bbox","xmin") < xmax) & (pc.field("bbox","xmax") > xmin) & (pc.field("bbox","ymin") < ymax) & (pc.field("bbox","ymax") > ymin))
t0=time.time()
t = d.to_table(filter=f)
print(t.num_rows, "rows", round(time.time()-t0), "s")
pq.write_table(t, out)
