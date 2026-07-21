import sys
sys.path.insert(0, ".")
from src.collectors.server_collector import WindowsServerCollector

info = WindowsServerCollector().collect()
print(info)
print()
print("--- to_dict() output ---")
d = info.to_dict()
for k, v in d.items():
    if k != "drives":
        print(f"  {k}: {v}")
print(f"  drives ({len(d['drives'])}):")
for dr in d["drives"]:
    print(f"    {dr}")
