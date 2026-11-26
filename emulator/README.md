# Emulator: hearing presets without the module

Goal: press **Randomize**, hear the result. The plan is to run RYK's real firmware (bit-exact) in an RP2040
emulator, rather than rewriting the synth engine.

## Plan

1. **Emulator core.** Start from [rp2040js](https://github.com/wokwi/rp2040js) (MIT, runs in the browser and in
   Node). First test: boot `VWave_V1.25_XRA.uf2` and see how far it gets.
2. **Peripheral models the firmware needs:**
   * SPI0 on GPIO 16/18/19: the 25xx EEPROM (CS GPIO22, load the editor's image) and the I/O expander (CS GPIO17,
     returns button and encoder state)
   * ADC (`0x4004C000`, GPIO 26–29): CV inputs, joystick. Feed fixed values or automation.
   * UART1 RX on GPIO9: send MIDI note-on/off to play notes
   * PIO + DMA: the likely audio path (pins and format still to trace; `pio_gpio_init` is at `0x10000368`). Capture samples at the PIO TX FIFO instead of
     simulating the I2S/DAC wire protocol.
3. **Render offline.** "Render 4 s of C3 with slot N" → WAV → play in the page.
4. **Then** wire it into the editor: Randomize → render → listen → keep or roll again.

## Open questions

* **Speed.** The firmware runs at 400 MHz. A JavaScript emulator will be many times slower than real time, so expect
  offline rendering (seconds of compute per second of audio), not live playing. Measure before optimising: idle
  time spent in `wfe` can be skipped.
* **Second core.** Check whether the DSP runs on core 1 (`multicore_launch_core1` handshake through the SIO FIFO).
  rp2040js's dual-core support needs checking against that.
* **Audio format.** Find the PIO program, its clock divider and the DMA setup to get the sample rate and word
  format.
* **The firmware file stays local.** `firmware/` is git-ignored. Don't commit RYK's binary.
