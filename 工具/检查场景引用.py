from pathlib import Path
import re
root = Path(__file__).resolve().parents[1]
pattern = re.compile(r"@([^@]+)@")
missing = []
checked = 0
for path in root.rglob("*.usda"):
    text = path.read_text(encoding="utf-8", errors="replace")
    for match in pattern.finditer(text):
        asset = match.group(1).strip().split("<", 1)[0].strip()
        if not asset or "://" in asset or asset.startswith("anon:"):
            continue
        checked += 1
        target = (path.parent / asset).resolve()
        if not target.exists():
            missing.append(f"{path.relative_to(root)} -> {asset}")
required = [
    root / "集装箱码头" / "环境材质" / "前沿混凝土板.jpg",
    root / "集装箱码头" / "环境材质" / "混凝土细部法线.png",
    root / "无人机模型" / "NTNU_ARL-Robot-1" / "官方机体" / "configuration" / "arl_robot_1_base.usd",
]
for item in required:
    checked += 1
    if not item.exists():
        missing.append("缺少 " + str(item.relative_to(root)))
print(f"checked={checked} missing={len(missing)}")
for line in missing:
    print(line)
raise SystemExit(1 if missing else 0)
