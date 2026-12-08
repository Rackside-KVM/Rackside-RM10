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
