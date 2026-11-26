MEMORY { RAM (rwx) : ORIGIN = 0x20030000, LENGTH = 4K }
SECTIONS { .text : { KEEP(*(.entry)) *(.text*) *(.rodata*) } > RAM
           /DISCARD/ : { *(.data*) *(.bss*) *(.ARM.*) *(.comment) } }
