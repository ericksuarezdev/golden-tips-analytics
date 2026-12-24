import os
from app import create_app
app=create_app()
if __name__=="__main__":
    host=os.getenv("HOST","127.0.0.1")
    port=int(os.getenv("PORT","5000"))
    if os.getenv("GOLDEN_OPEN_BROWSER")=="1":
        import threading, webbrowser
        timer=threading.Timer(3,lambda:webbrowser.open(f"http://127.0.0.1:{port}"))
        timer.daemon=True
        timer.start()
    app.run(host=host,port=port,debug=False)
