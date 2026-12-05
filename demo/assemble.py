import json, os, subprocess
import imageio_ffmpeg
S = os.path.dirname(os.path.abspath(__file__)); FF = imageio_ffmpeg.get_ffmpeg_exe()
m = json.load(open(os.path.join(S, "frames.json")))
t0, ts = m["t_start"], m["frames"]
total = m["marks"][-1] + m["scenes"][-1]["duration"] + 1.5
# frame list: frames are shown from their timestamp until the next one
idx = [i for i, t in enumerate(ts) if t >= t0]
first = max(0, idx[0] - 1) if idx else 0
seq = [first] + idx
lines = []
for k, i in enumerate(seq):
    start = max(0.0, ts[i] - t0) if k else 0.0
    end = (ts[seq[k + 1]] - t0) if k + 1 < len(seq) else total
    if end - start <= 0: continue
    lines.append(f"file 'frames/{i:06d}.jpg'\nduration {end - start:.4f}")
lines.append(f"file 'frames/{seq[-1]:06d}.jpg'")
open(os.path.join(S, "frames.txt"), "w").write("\n".join(lines) + "\n")
# narration: each scene's wav placed at its mark
ins, flt = [], []
for n, (sc, mk) in enumerate(zip(m["scenes"], m["marks"])):
    ins += ["-i", os.path.join(S, "audio", sc["id"] + ".wav")]
    ms = int(round(mk * 1000))
    flt.append(f"[{n}:a]adelay={ms}|{ms}[a{n}]")
flt.append("".join(f"[a{n}]" for n in range(len(m["scenes"]))) + f"amix=inputs={len(m['scenes'])}:normalize=0,apad,atrim=0:{total:.3f}[out]")
subprocess.run([FF, "-y", "-loglevel", "error", *ins, "-filter_complex", ";".join(flt), "-map", "[out]", "-ar", "48000", os.path.join(S, "narration.wav")], check=True)
# subtitles
def ts_(x):
    h, r = divmod(x, 3600); mi, s = divmod(r, 60)
    return f"{int(h):02d}:{int(mi):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"
srt, k = [], 1
for sc, mk in zip(m["scenes"], m["marks"]):
    for a, b, text in sc["chunks"]:
        srt.append(f"{k}\n{ts_(mk + a / 1000)} --> {ts_(mk + b / 1000)}\n{text}\n"); k += 1
open(os.path.join(S, "visual-task-factory-demo.srt"), "w").write("\n".join(srt))
# final video
out = os.path.join(S, "visual-task-factory-demo.mp4")
subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(S, "frames.txt"),
                "-i", os.path.join(S, "narration.wav"),
                "-vf", "fps=30,scale=1920:1200:flags=lanczos:in_range=full:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", out], check=True, cwd=S)
r = subprocess.run([FF, "-i", out], capture_output=True, text=True).stderr
print([l.strip() for l in r.splitlines() if "Duration" in l or "Stream" in l]); print(os.path.getsize(out) // 1024 // 1024, "MB")
