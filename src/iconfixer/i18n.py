"""Translations of the interface. English is the language of the source code."""

from gi.repository import GLib

PORTUGUESE = {
    "Click the window without an icon · Esc cancels":
        "Clique na janela sem ícone · Esc cancela",
    "What has no icon?": "O que está sem ícone?",
    "Pick the window of an app, or a type of file.":
        "Escolha a janela de um app ou um tipo de arquivo.",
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
    # File types
    "Fix a File Type": "Corrigir tipo de arquivo",
    "Which extension?": "Qual extensão?",
    "Type it, or choose a file that has it.": "Digite ou escolha um arquivo que a tenha.",
    "Choose a File…": "Escolher arquivo…",
    "Choose a File": "Escolher arquivo",
    "Extension, such as .rpp": "Extensão, como .rpp",
    "Without an icon in your folders": "Sem ícone nas suas pastas",
    "Files found: {count}": "Arquivos encontrados: {count}",
    "None found.": "Nenhuma encontrada.",
    "That is not a file extension": "Isso não é uma extensão de arquivo",
    "That file has no extension": "Esse arquivo não tem extensão",
    "Could not check the extension: {error}": "Não foi possível verificar a extensão: {error}",
    "The system does not know this extension. IconFixer will register it.":
        "O sistema não conhece esta extensão. O IconFixer vai registrá-la.",
    "This type already has an icon. You can still change it.":
        "Este tipo já tem um ícone. Se quiser, troque.",
    "The system knows this type, but shows a generic icon for it.":
        "O sistema conhece este tipo, mas mostra um ícone genérico para ele.",
    "Applies to all files of the type {type}.": "Vale para todos os arquivos do tipo {type}.",
    "IconFixer changed the icon of this type.": "O IconFixer alterou o ícone deste tipo.",
    "Restore Original Icon": "Restaurar ícone original",
    "Original icon restored": "Ícone original restaurado",
    "Could not restore: {error}": "Não foi possível restaurar: {error}",
    "Choose the Icon": "Escolher ícone",
    "Icon Saved": "Ícone salvo",
    "If the old icon is still there, close all windows of the file manager and open it again.":
        "Se o ícone antigo continuar, feche todas as janelas do gerenciador de arquivos e abra de novo.",
    "Icon Saved, but Not in Use": "Ícone salvo, mas não usado",
    "Something else in the system decides the icon of this type. You can undo the change.":
        "Outra coisa no sistema define o ícone deste tipo. Você pode desfazer a alteração.",
    "Fix Another Type": "Corrigir outro tipo",
    # Where an icon came from (see icons.py, hostside.py and filetypes.py)
    "Generated": "Gerado",
    "App": "App",
    "Text": "Texto",
    "Document": "Documento",
    "Spreadsheet": "Planilha",
    "Image": "Imagem",
    "Audio": "Áudio",
    "Video": "Vídeo",
    "Archive": "Compactado",
    "Script": "Script",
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
