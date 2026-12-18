# O Streamlit Community Cloud abre este arquivo.
# Ele apenas executa o app principal (app.py) a cada atualização da página.
import runpy

runpy.run_path("app.py", run_name="__main__")
