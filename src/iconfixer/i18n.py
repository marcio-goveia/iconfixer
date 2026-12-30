"""Translations of the interface. English is the language of the source code."""

from gi.repository import GLib

PORTUGUESE = {
    "Click the window without an icon · Esc cancels":
        "Clique na janela sem ícone · Esc cancela",
    "Which window has no icon?": "Qual janela está sem ícone?",
    "Click the button, then the app's window.": "Clique no botão e depois na janela do app.",
    "Pick a Window": "Escolher janela",
    "Works Only on GNOME": "Funciona apenas no GNOME",
    "IconFixer cannot identify windows on other desktops yet.":
        "O IconFixer ainda não sabe identificar janelas em outros ambientes.",
    "Extensions Are Turned Off": "As extensões estão desligadas",
    "Turn them on in GNOME's Extensions app, then open IconFixer again.":
        "Ligue as extensões no app Extensões do GNOME e abra o IconFixer de novo.",
    "Log In Again to Finish": "Falta entrar de novo na sessão",
    "GNOME loads the IconFixer extension at the next login.":
        "O GNOME só carrega a extensão do IconFixer no próximo login.",
    "Log Out…": "Encerrar sessão…",
    "Turn On Window Picking": "Ative a seleção de janelas",
    "Turn On Extension": "Ativar extensão",
    "Add IconFixer to the Menu": "Adicionar o IconFixer ao menu",
    "IconFixer is in the applications menu": "O IconFixer está no menu de aplicativos",
    "Cancel": "Cancelar",
    "Fix Icon": "Corrigir ícone",
    "Create Launcher": "Criar atalho",
    "Other File…": "Outro arquivo…",
    "Icon": "Ícone",
    "No icon found. Choose an image file.":
        "Nenhum ícone encontrado. Escolha um arquivo de imagem.",
    "Launcher": "Atalho",
    "Target": "Destino",
    "Create a new launcher": "Criar um atalho novo",
    "Name": "Nome",
    "Command": "Comando",
    "Saving also links the launcher to this window.":
        "Salvar também associa o atalho a esta janela.",
    "The launcher's program was not found, so check the command.":
        "O programa do atalho não foi encontrado, então confira o comando.",
    "File": "Arquivo",
    "Check the Launcher": "Conferir atalho",
    "Launcher Saved": "Atalho salvo",
    "Checking whether GNOME recognized the window…":
        "Conferindo se o GNOME reconheceu a janela…",
    "Fix Another Window": "Corrigir outra janela",
    "Undo": "Desfazer",
    "Done": "Pronto",
    "Analyzing…": "Analisando…",
    "Images and executables": "Imagens e executáveis",
    "Choose an Icon": "Escolher ícone",
    "Chosen": "Escolhido",
    "That file has no square icon that can be used":
        "Esse arquivo não tem um ícone quadrado que possa ser usado",
    "GNOME has matched the window to this launcher.":
        "O GNOME já associou a janela a este atalho.",
    "Launcher Saved, but Not Matched": "Atalho salvo, mas não associado",
    "Close and open the app for the icon to show up.":
        "Feche e abra o app para o ícone aparecer.",
    "Change undone": "Alteração desfeita",
    "Pick a window right away": "Escolher uma janela imediatamente",
    "The launcher already matches the window and its icon exists. You can still change the icon.":
        "O atalho já está associado à janela e o ícone existe. Se quiser, troque o ícone.",
    "The launcher matches the window, but its icon was not found.":
        "O atalho está associado à janela, mas o ícone dele não foi encontrado.",
    "The app has a launcher, but it does not match this window.":
        "Existe um atalho para o app, mas ele não está associado a esta janela.",
    "No launcher (.desktop file) matches this window.":
        "Nenhum atalho .desktop corresponde a esta janela.",
    "The window does not report its class, so GNOME may be unable to match it to the launcher.":
        "A janela não informa sua classe, então o GNOME pode não conseguir associá-la ao atalho.",
    "Could not read the window's process. Fill in the command.":
        "Não foi possível ler o processo da janela. Preencha o comando.",
    "Could not add to the menu: {error}": "Não foi possível adicionar ao menu: {error}",
    "Could not install the extension: {error}":
        "Não foi possível instalar a extensão: {error}",
    "Fix “{name}”": "Corrigir “{name}”",
    "Could not pick the window: {error}": "Não foi possível escolher a janela: {error}",
    "Could not analyze the window: {error}": "Falha ao analisar a janela: {error}",
    "Invalid launcher: {error}": "Atalho inválido: {error}",
    "Could not save: {error}": "Não foi possível salvar: {error}",
    "Could not undo: {error}": "Não foi possível desfazer: {error}",
    "GNOME only tells which window you clicked through an extension. IconFixer brings its own; after turning it on, log out and in once.":
        "O GNOME só revela em qual janela você clicou por meio de uma extensão. O IconFixer já traz a dele; depois de ativar, entre de novo na sessão uma vez.",
    "GNOME does not recognize the window yet. Close the app and open it from the launcher.":
        "O GNOME ainda não reconhece a janela. Feche o app e abra pelo atalho.",
    "The class “{name}” is generic: other apps that use it will show this icon too.":
        "A classe “{name}” é genérica: outros apps que usam a mesma classe também vão aparecer com este ícone.",
    "Arguments left out of the command: {arguments}":
        "Argumentos deixados de fora do comando: {arguments}",
    # Where an icon came from (see icons.py and hostside.py)
    "Window": "Janela",
    "Current": "Atual",
    "Theme": "Tema",
    "Executable": "Executável",
    "App folder": "Pasta do app",
}


def _translations(languages: list[str]) -> dict[str, str]:
    """Translations for the first language, in the user's order, that we have."""
    for language in languages:
        if language.startswith("pt"):
            return PORTUGUESE
        if language.startswith("en"):
            break
    return {}


_current = _translations(GLib.get_language_names())


def _(text: str) -> str:
    return _current.get(text, text)
