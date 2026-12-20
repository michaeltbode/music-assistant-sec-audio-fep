"""Constants for Secure Audio FE-P."""

CONF_GATEWAY_URL = "gateway_url"
CONF_CA_PATH = "ca_path"
CONF_CLIENT_CERT_PATH = "client_cert_path"
CONF_CLIENT_KEY_PATH = "client_key_path"
CONF_PLAYERS = "players"

DEFAULT_GATEWAY_URL = "https://gateway.invalid:18095"
DEFAULT_CA_PATH = "/run/sec-audio-fep/ca.crt"
DEFAULT_CLIENT_CERT_PATH = "/run/sec-audio-fep/client.crt"
DEFAULT_CLIENT_KEY_PATH = "/run/sec-audio-fep/client.key"
DEFAULT_PLAYERS = "speaker-1:Speaker 1"
