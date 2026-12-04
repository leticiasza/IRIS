import sounddevice as sd

from iris.voice.microfone import TAXA_AMOSTRAGEM, nivel

print("=== Dispositivos de entrada ===")
for indice, dispositivo in enumerate(sd.query_devices()):
    if dispositivo["max_input_channels"] > 0:
        print(f"  {indice}: {dispositivo['name']}")
try:
    print("\nPadrão do Windows:", sd.query_devices(kind="input")["name"])
except Exception as erro:
    print("\nNão há dispositivo de entrada padrão:", erro)

print("\n=== Teste dos bipes ===")
try:
    import winsound

    winsound.Beep(880, 200)
    winsound.Beep(440, 200)
except Exception as erro:
    print("Erro no bipe:", erro)
input("Você ouviu dois bipes (agudo e depois grave)? Aperte Enter para continuar...")

print("\n=== Teste do microfone ===")
print("Fale NORMALMENTE nos primeiros 6 segundos e fique em SILÊNCIO nos 3 últimos.")
input("Aperte Enter para começar...")

tamanho = int(TAXA_AMOSTRAGEM * 0.1)
niveis = []
try:
    with sd.InputStream(samplerate=TAXA_AMOSTRAGEM, channels=1, dtype="int16", blocksize=tamanho) as fluxo:
        for i in range(90):
            dados, _ = fluxo.read(tamanho)
            niveis.append(nivel(dados))
            if (i + 1) % 5 == 0:
                pico = max(niveis[-5:])
                print(f"{(i + 1) / 10:4.1f}s  nível {pico:6.0f}  {'#' * min(int(pico / 50), 60)}")
except Exception as erro:
    print("\nERRO ao abrir o microfone:", erro)
    raise SystemExit(1)

fala = sorted(niveis[:60])
silencio = niveis[65:]
fala_tipica = fala[int(len(fala) * 0.9)]
ruido_maximo = max(silencio)

print(f"\nNível típico falando:  {fala_tipica:.0f}")
print(f"Nível máximo no silêncio: {ruido_maximo:.0f}")
if fala_tipica <= ruido_maximo * 1.5:
    print("PROBLEMA: a fala quase não se distingue do ruído. Microfone errado, mudo ou muito baixo.")
else:
    print(f"IRIS_NIVEL_MINIMO sugerido: {int((fala_tipica + ruido_maximo) / 2)}")