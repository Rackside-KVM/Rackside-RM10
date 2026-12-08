#include "i18n.h"

static enum lang current = LANG_EN;

static const char *const texts[T_COUNT][LANG_COUNT] = {
	[T_TEMP] = { "TEMP", "TEMP" },
	[T_UP] = { "UP", "ATIVO" },
	[T_LAN] = { "LAN", "CABO" },
	[T_NET] = { "NET", "REDE" },
	[T_NONE] = { "NONE", "NENHUMA" },
	[T_NO_ADDRESS] = { "NO ADDRESS", "SEM ENDEREÇO" },
	[T_TAP_SETUP] = { "TAP TO SET UP ›", "CONFIGURAR ›" },
	[T_CLOCK_NOT_SET] = { "CLOCK NOT SET", "SEM HORA" },

	[T_CLOCK] = { "Clock", "Relógio" },
	[T_NETWORK] = { "Network", "Rede" },
	[T_WIFI] = { "Wi‑Fi", "Wi‑Fi" },
	[T_HDMI_INPUT] = { "HDMI input", "Entrada HDMI" },
	[T_SERIAL] = { "Serial", "Serial" },
	[T_DISPLAY] = { "Display", "Tela" },
	[T_DEVICE] = { "Device", "Aparelho" },
	[T_LOCK] = { "Lock", "Bloquear" },

	[T_SYSTEM] = { "SYSTEM", "SISTEMA" },
	[T_BUILD] = { "BUILD", "BUILD" },
	[T_SERIAL_NUMBER] = { "SERIAL", "SÉRIE" },
	[T_UP_FOR] = { "UP FOR", "LIGADO HÁ" },
	[T_WEB] = { "WEB", "WEB" },
	[T_NO_NETWORK_LOWER] = { "no network", "sem rede" },

	[T_STEP_SYSTEM] = { "SYSTEM", "SISTEMA" },
	[T_STEP_NETWORK] = { "NETWORK", "REDE" },
	[T_STEP_VIDEO] = { "VIDEO", "VÍDEO" },
	[T_STEP_WEB] = { "WEB", "WEB" },
	[T_MSG_SYSTEM] = { "Starting the system…", "Iniciando o sistema…" },
	[T_MSG_NETWORK] = { "Waiting for the network…", "Esperando a rede…" },
	[T_MSG_VIDEO] = { "Starting the video capture…", "Iniciando a captura de vídeo…" },
	[T_MSG_WEB] = { "Starting the web page…", "Iniciando a página web…" },
	[T_READY] = { "Ready", "Pronto" },

	[T_HOLD_RESTART] = { "Hold to restart", "Segure para reiniciar" },
	[T_RESTARTING] = { "Restarting…", "Reiniciando…" },
	[T_HOLD_HINT] = { "Hold 1 s, like the power button", "Segure 1 s, como o botão de ligar" },
	[T_ERR_CAPTURE_TITLE] = { "Video capture is not answering", "A captura de vídeo não responde" },
	[T_ERR_CAPTURE_TEXT] = {
		"The capture chip did not respond after 3 tries. The web page still works, without video.",
		"O chip de captura não respondeu após 3 tentativas. A página web continua funcionando, sem vídeo.",
	},

	[T_OFFLINE] = { "OFFLINE", "OFFLINE" },
	[T_NO_NETWORK] = { "No network", "Sem rede" },
	[T_OFFLINE_HINT] = { "Plug in a cable, or pick a Wi\u2011Fi here or from your phone.",
			     "Ligue um cabo, ou escolha um Wi\u2011Fi aqui ou pelo celular." },
	[T_CABLE] = { "CABLE", "CABO" },
	[T_UNPLUGGED] = { "UNPLUGGED", "DESLIGADO" },
	[T_PLUGGED] = { "NO ADDRESS", "SEM ENDEREÇO" },
	[T_NET_ON_WIFI_SIG] = { "On %s, signal %d%%.", "Na rede %s, sinal %d%%." },
	[T_NET_ON_WIFI] = { "On %s.", "Na rede %s." },
	[T_NET_ON_CABLE] = { "On the cable.", "Pelo cabo." },
	[T_NET_OPEN] = { "Open the name above in a browser.", "Abra o endereço acima no navegador." },
	/* %s: the saved network's name, in capitals */
	[T_NOT_FOUND] = { "%s NOT FOUND", "%s AUSENTE" },
	[T_NOT_SET_UP] = { "NOT SET UP", "NÃO CONFIGURADO" },
	[T_MANUAL] = { "Manual setup", "Manual" },
	[T_BY_PHONE] = { "By phone", "Pelo celular" },

	[T_WIFI_TITLE] = { "Wi-Fi", "Wi-Fi" },
	[T_BY_PHONE_TAG] = { "BY PHONE", "CELULAR" },
	[T_PHONE_STEP1] = { "STEP 1 OF 2", "PASSO 1 DE 2" },
	[T_PHONE_JOIN] = { "Join with your phone", "Entre pelo celular" },
	[T_PHONE_SCAN] = { "Scan with the phone camera.", "Aponte a câmera do celular." },
	[T_PHONE_NAME] = { "NAME", "NOME" },
	[T_PHONE_PASS] = { "PASS", "SENHA" },
	[T_PHONE_STEP2] = { "STEP 2 OF 2", "PASSO 2 DE 2" },
	[T_PHONE_PICK] = { "Pick your network", "Escolha sua rede" },
	[T_PHONE_JOINED] = { "Phone joined. The page opens on its own; if not, scan this.",
			     "Celular conectado. A página abre sozinha; se não, leia este código." },
	[T_PHONE_PAGE] = { "PAGE", "PÁGINA" },
	[T_PHONE_STARTING] = { "Turning on the device's Wi-Fi…", "Ligando o Wi-Fi do aparelho…" },
	[T_PHONE_FAILED] = { "Could not turn on the device's Wi-Fi. Close and try again.",
			     "Não deu para ligar o Wi-Fi do aparelho. Feche e tente de novo." },
	[T_SEARCHING] = { "Searching…", "Procurando…" },
	[T_SCAN_FAILED] = { "Could not search. Go back and try again.", "Não deu para procurar. Volte e tente de novo." },
	[T_NONE_FOUND] = { "No networks found", "Nenhuma rede encontrada" },
	[T_NOTE_CONNECTED] = { "Connected", "Conectado" },
	[T_NOTE_SAVED] = { "Saved · tap to join", "Salva · toque para entrar" },
	[T_NOTE_OPEN] = { "Open · tap to join", "Aberta · toque para entrar" },
	[T_NOTE_PASSWORD] = { "Password · tap to type it", "Senha · toque para digitar" },
	[T_NOTE_UNSUPPORTED] = { "Security not supported", "Segurança não suportada" },

	[T_PASSWORD] = { "password", "senha" },
	[T_JOIN] = { "Join", "Entrar" },

	[T_JOINING_TAG] = { "JOINING", "ENTRANDO" },
	/* %s: the network's name */
	[T_JOINING_TITLE] = { "Joining %s", "Entrando em %s" },
	[T_JOINING_TEXT] = { "This takes up to 30 seconds. The device keeps its old network if this one does not answer.",
			     "Leva até 30 segundos. Se esta rede não responder, o aparelho fica na rede de antes." },
	[T_NOT_JOINED] = { "NOT JOINED", "NÃO ENTROU" },
	[T_FAILED_TITLE] = { "Could not join %s", "Não entrou em %s" },
	[T_ERR_WRONG_PASSWORD] = { "Wrong password.", "Senha errada." },
	[T_ERR_NO_ANSWER] = { "The network did not answer.", "A rede não respondeu." },
	[T_TRY_AGAIN] = { "Try again", "Tentar de novo" },
	[T_OTHER_NETWORK] = { "Other network", "Outra rede" },
	[T_ONLINE] = { "ONLINE", "ONLINE" },
	[T_CONNECTED_TO] = { "Connected to %s", "Conectado a %s" },
	[T_DONE_TEXT] = { "Wi\u2011Fi setup closed. Open this address on any computer in the network:",
			  "Configuração encerrada. Abra este endereço em qualquer computador da rede:" },

	[T_SIGNAL] = { "SIGNAL", "SINAL" },
	[T_NO_SIGNAL] = { "NO SIGNAL", "SEM SINAL" },
	[T_WATCHING] = { "WATCHING", "ASSISTINDO" },
	[T_HDMI_OUT] = { "HDMI OUT", "SAÍDA" },
	[T_OUT_OPEN] = { "Open", "Aberta" },
	[T_OUT_CLOSED] = { "Closed", "Fechada" },
	[T_PREVIEW] = { "Preview", "Prévia" },
	[T_LIVE] = { "LIVE", "AO VIVO" },
	[T_INPUT] = { "INPUT", "ENTRADA" },

	[T_CREDITS_TAG] = { "CREDITS ›", "CRÉDITOS ›" },
	[T_OPEN_SOURCE] = { "Open source", "Código aberto" },
	/* %d: how many packages */
	[T_PACKAGES] = { "%d PACKAGES", "%d PACOTES" },
	[T_CREDITS_INTRO] = { "This system is built from free software. Thanks to everyone behind it.",
			      "Este sistema é feito de software livre. Obrigado a quem faz cada parte." },
	[T_CREDITS_MORE] = { "Every package, its license text and where to get the source:",
			     "Todos os pacotes, o texto de cada licença e onde baixar o código:" },

	[T_LIGHT] = { "LIGHT", "LUZ" },
	[T_TURN_OFF_AFTER] = { "TURN OFF AFTER", "APAGAR APÓS" },
	[T_NEVER] = { "Never", "Nunca" },
	[T_LANGUAGE] = { "LANGUAGE", "IDIOMA" },

	[T_DHCP] = { "DHCP", "DHCP" },
	[T_STATIC] = { "STATIC", "FIXO" },
	[T_NOT_CONNECTED] = { "Not connected", "Não conectado" },

	[T_ENTER_PIN] = { "Enter PIN", "Digite o PIN" },
	[T_WRONG_PIN] = { "Wrong PIN", "PIN errado" },
	[T_NEW_PIN] = { "New PIN", "Novo PIN" },
	[T_REPEAT_PIN] = { "Repeat PIN", "Repita o PIN" },
	[T_PIN_MISMATCH] = { "Didn't match", "Não confere" },
	/* %d: seconds */
	[T_WAIT_S] = { "Wait %d s", "Aguarde %d s" },
	[T_LOCK_WITH_PIN] = { "Lock with PIN", "Bloquear com PIN" },
	[T_LOCK_HINT] = { "Asks for it when the screen wakes", "Pede ao acordar a tela" },
	[T_SERIAL_TITLE] = { "Serial console", "Console serial" },
	[T_SERIAL_ON] = { "ON · USB", "LIGADO · USB" },
	[T_SERIAL_OFF] = { "OFF", "DESLIGADO" },
	[T_SERIAL_ON_HINT] = { "Asks for the root password", "Pede a senha de root" },
	[T_SERIAL_OFF_HINT] = { "No serial port on the USB cable", "Sem porta serial no cabo USB" },
	[T_SERIAL_WARN] = { "Anyone at the controlled computer can try to log in here. Changing it reconnects the keyboard and mouse.",
			    "Quem estiver no computador controlado pode tentar entrar por aqui. Mudar reconecta teclado e mouse." },
	[T_SERIAL_FORCED] = { "Always on in this build", "Sempre ligado nesta versão" },
	[T_SERIAL_NO_ROOT] = { "Set a root password on the web first", "Defina a senha de root na web antes" },
	[T_SERIAL_NO_PIN] = { "Set a PIN in Display first", "Defina antes um PIN em Tela" },
	[T_SERIAL_CHANGING] = { "Changing…", "Mudando…" },
	[T_SERIAL_UNKNOWN] = { "Reading…", "Lendo…" },

	[T_WAKE] = { "Wake", "Acordar" },
	[T_SENT] = { "Sent", "Enviado" },
	[T_NO_SIGNAL_HEAD] = { "No signal", "Sem sinal" },
	[T_NO_SIGNAL_LINE] = { "The computer may be asleep or the cable loose.",
			       "O computador pode estar dormindo ou o cabo solto." },
	[T_WAKE_SENT] = { "Mouse and Shift sent", "Mouse e Shift enviados" },
	[T_WAIT_IMAGE] = { "Waiting for the image…", "Esperando a imagem…" },
	[T_SCREEN_OFF] = { "The screen is off", "A tela está apagada" },
	[T_SCREEN_OFF_LINE] = { "Video arrives, but the image is all black.",
				"O vídeo chega, mas a imagem está toda preta." },
	[T_SENT_WAITING] = { "Mouse and Shift sent. Waiting for the image…",
			     "Mouse e Shift enviados. Esperando a imagem…" },
	[T_TIME_ZONE] = { "TIME ZONE", "FUSO HORÁRIO" },
	[T_TIME_ZONE_TITLE] = { "Time zone", "Fuso horário" },
	[T_FACTORY_RESET] = { "FACTORY RESET", "RESTAURAR PADRÃO" },
	[T_RESET_BUTTON] = { "RESET BUTTON", "BOTÃO RESET" },
	[T_KEEP_HOLDING] = { "Keep holding", "Continue segurando" },
	[T_KEEP_HOLDING_TEXT] = { "Erases all settings: the web password, the network and the PIN. Release to cancel.",
				  "Apaga todas as configurações: a senha web, a rede e o PIN. Solte para cancelar." },
	[T_ERASING] = { "Erasing settings", "Apagando" },
	[T_ERASING_TEXT] = { "The device restarts. Then the web asks for a new password.",
			     "O aparelho reinicia. Depois a web pede uma senha nova." },
	[T_WEB_SETUP] = { "WEB SETUP", "CONFIGURAÇÃO" },
	[T_SETUP_CODE] = { "Setup code", "Código" },
	[T_SETUP_CODE_TEXT] = { "Type it on the web page to create the admin password.",
				"Digite na página web para criar a senha." },
};

void i18n_set(enum lang lang)
{
	if (lang < LANG_COUNT)
		current = lang;
}

enum lang i18n_get(void)
{
	return current;
}

const char *tx(enum text id)
{
	return texts[id][current];
}
