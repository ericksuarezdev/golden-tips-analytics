"""Local-only helper: enables V11 without replacing existing provider credentials."""
from pathlib import Path
import getpass,re,secrets,shutil
base=Path(__file__).resolve().parent
env=base/".env"
if not env.exists(): shutil.copyfile(base/".env.example",env)
text=env.read_text(encoding="utf-8-sig")
def get(key):
    m=re.search(r"(?m)^\s*"+re.escape(key)+r"\s*=([^\r\n]*)",text)
    return m.group(1).strip().strip("\"'") if m else ""
def setvar(key,value):
    global text
    if re.search(r"(?m)^\s*"+re.escape(key)+r"\s*=",text):
        text=re.sub(r"(?m)^\s*"+re.escape(key)+r"\s*=.*$",lambda _:key+"="+value,text)
    else: text=text.rstrip()+"\n"+key+"="+value+"\n"
if len(get("APP_PASSWORD"))<12:
    print("Crea una contraseña de administrador (mínimo 12 caracteres). No se verá mientras escribes.")
    while True:
        password=getpass.getpass("Contraseña: ")
        if len(password)>=12 and not any(c in password for c in '\r\n"\'\\#') and password==getpass.getpass("Repite la contraseña: "): break
        print("Debe coincidir, tener 12 caracteres y no contener comillas, barra inversa ni #.")
    setvar("APP_PASSWORD",'"'+password+'"')
if len(get("SECRET_KEY"))<32: setvar("SECRET_KEY",secrets.token_urlsafe(48))
setvar("COMMERCIAL_ENABLED","1")
setvar("BETA_MODE","1")
setvar("AUTO_SYNC","0")
# Preserve already configured real-data consent; absent values default safely.
if not get("PUBLIC_REAL_DATA"): setvar("PUBLIC_REAL_DATA","0")
if not get("COMMERCIAL_API_REAL"): setvar("COMMERCIAL_API_REAL","0")
temp=base/".env.tmp"
temp.write_text(text.rstrip()+"\n",encoding="utf-8")
temp.replace(env)
print("Portal comercial activado. Usa el usuario admin y tu APP_PASSWORD.")
print("No se han modificado las claves de proveedores ni la base de datos.")
