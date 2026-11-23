# claude_cli.py — chama o Claude Code (claude -p) para escrever um texto. Usado para o roteiro e para a ficha do ambiente.
# O prompt vai pelo stdin (o atalho .cmd do Windows corta prompts de várias linhas) e roda numa pasta neutra, sem o CLAUDE.md do projeto.
import os, shutil, subprocess, tempfile


def achar_exe():
    return os.environ.get("CLAUDE_EXE", "").strip().strip('"') or shutil.which("claude")


def texto(prompt: str, sistema: str, timeout: int = 420):
    """Devolve o texto que o Claude respondeu, ou None se o Claude não estiver disponível / falhar."""
    exe = achar_exe()
    if not exe:
        return None
    modelo = (os.environ.get("ESTUDIO_CLAUDE_MODELO") or "sonnet").strip()
    r = subprocess.run([exe, "-p", "--model", modelo, "--output-format", "text", "--system-prompt", sistema], input=prompt, capture_output=True, text=True,
                       cwd=tempfile.gettempdir(), encoding="utf-8", errors="replace", timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (r.stdout or "").strip() or None
