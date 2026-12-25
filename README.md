# Secure Audio FE-P Player Provider for Music Assistant

A Music Assistant player provider that relays continuous audio to a separately deployed, mutually authenticated HTTPS audio gateway.

## What is the FE-P Gateway?

The FE-P Gateway is a separately deployed, local audio service that allows Music Assistant to send audio to compatible Reolink FE-P camera speakers.

The gateway acts as a controlled bridge between Music Assistant and the camera network. This is particularly useful in installations where cameras are isolated on a separate VLAN and direct access from Music Assistant is intentionally restricted.

Music Assistant connects to the gateway over HTTPS using mutual TLS (mTLS). The gateway authenticates the client and handles audio delivery to the configured camera speakers.

The architecture is designed to provide:

- **Local audio delivery:** No cloud service is required for the gateway connection.
- **Network isolation:** Music Assistant does not require direct access to the camera VLAN.
- **Authenticated communication:** TLS server verification and client certificates are required.
- **Controlled speaker access:** Playback is restricted to explicitly configured targets.

The gateway is a separate component and must be deployed and configured before this provider can deliver audio. This provider does not install or configure the gateway automatically.

## Security model

- TLS server verification is mandatory.
- A client certificate and private key are mandatory.
- No certificate-verification bypass is provided.
- Player targets are an explicit local allowlist configured by the administrator.
- The provider accepts no arbitrary gateway URL or target from playback requests.
- Audio is streamed with backpressure; tracks are not buffered to disk by this provider.
- The provider does not poll.

## Runtime configuration

The Music Assistant host/container must expose these files read-only:

- `/run/sec-audio-fep/ca.crt`
- `/run/sec-audio-fep/client.crt`
- `/run/sec-audio-fep/client.key`

After adding the provider, configure:

- **Gateway URL** — an HTTPS origin, including the gateway port.
- **Player targets** — comma-separated `target:Display Name` entries.
- Certificate paths if different from the defaults above.

The target token is sent only as the final path component of `/play/<target>` and `/stop/<target>`. Targets are validated locally before use.

## Music Assistant

This provider is designed for Music Assistant 2.11's PlayerProvider/PlayerProtocol API and uses continuous-stream playback.

## License

Apache-2.0.
