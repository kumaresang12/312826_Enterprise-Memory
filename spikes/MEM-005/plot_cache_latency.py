import matplotlib.pyplot as plt

def load_latencies(file_name):
    with open(file_name) as f:
        return [float(line.strip()) for line in f.readlines()]

miss_latencies = load_latencies("cache_miss_latencies.txt")
hit_latencies = load_latencies("cache_hit_latencies.txt")

avg_miss = sum(miss_latencies) / len(miss_latencies)
avg_hit = sum(hit_latencies) / len(hit_latencies)

plt.figure()
plt.bar(
    ["Cache Miss", "Cache Hit"],
    [avg_miss, avg_hit]
)
plt.ylabel("Retrieval Time (ms)")
plt.title("Embedding Retrieval Time: Cache Miss vs Cache Hit")

# ✅ Save to PNG
plt.savefig("cache_hit_vs_miss_latency.png", dpi=300, bbox_inches="tight")

# (Optional) also display on screen
plt.show()
