# Builds the RAM routine the editor uploads through the RP2040 bootrom (PICOBOOT EXEC).
# Needs arm-none-eabi-gcc (Debian/Ubuntu: apt install gcc-arm-none-eabi; macOS: brew install --cask gcc-arm-embedded).
CC=arm-none-eabi-gcc
OBJCOPY=arm-none-eabi-objcopy
CFLAGS=-mcpu=cortex-m0plus -mthumb -Os -ffreestanding -nostdlib -fno-builtin -Wall -Wextra

stub.bin: stub.elf
	$(OBJCOPY) -O binary $< $@
	@ls -l $@

stub.elf: stub.c stub.ld
	$(CC) $(CFLAGS) -T stub.ld stub.c -o $@

clean:
	rm -f stub.elf stub.bin
.PHONY: clean
