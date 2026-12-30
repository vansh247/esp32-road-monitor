import sys, time
from pathlib import Path
import serial

port, folder = sys.argv[1], Path(sys.argv[2])
folder.mkdir(parents=True, exist_ok=True)
path = folder / f"log_{time.strftime('%Y%m%d_%H%M%S')}.csv"

with serial.Serial(port, 115200, timeout=2) as esp, open(path, "w") as f:
    f.write("time_ms,dist_mm,valid,ax,ay,az,gx,gy,gz\n")
    print("Saving to", path)
    count = 0
    try:
        while True:
            line = esp.readline().decode(errors="ignore").strip()
            parts = line.split(",")
            if len(parts) == 9 and parts[0].isdigit():
                f.write(line + "\n")
                count += 1
                if count % 40 == 0:
                    f.flush()
                    print(count, "rows | latest:", line)
            elif line:
                print("ESP32:", line)
    except KeyboardInterrupt:
        print("Saved", count, "rows")