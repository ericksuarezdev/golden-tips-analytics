
@app.get("/")
def index():
    f = ROOT/"static"/"index.html"
    if f.exists():
        return FileResponse(f)
    return {"status":"ok","app":"Golden Tips Pro","ir_a":"/docs"}

try:
    app.mount("/", StaticFiles(directory=ROOT/"static"), name="static")
except Exception:
    pass
