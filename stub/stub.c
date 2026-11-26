// VWave EEPROM RAM stub. Runs via RP2040 bootrom PICOBOOT EXEC; touches no flash.
// SPI is bit-banged on SIO so no clocks/peripherals beyond GPIO need setting up.
#include <stdint.h>
#define REG(a) (*(volatile uint32_t*)(a))
#define RESETS        0x4000c000u
#define RESETS_CLR    (RESETS + 0x3000u)
#define IO_BANK0      0x40014000u
#define PADS_BANK0    0x4001c000u
#define SIO           0xd0000000u
#define GPIO_IN       REG(SIO + 0x04)
#define OUT_SET       REG(SIO + 0x14)
#define OUT_CLR       REG(SIO + 0x18)
#define OE_SET        REG(SIO + 0x24)
#define OE_CLR        REG(SIO + 0x28)

#define PIN_MISO 16
#define PIN_EXP_CS 17   // I/O expander chip-select: held high (deselected)
#define PIN_SCK  18
#define PIN_MOSI 19
#define PIN_EE_CS 22    // 25xx SPI EEPROM chip-select

typedef struct {
  uint32_t magic;   // host writes 0x56574545 ("VWEE")
  uint32_t cmd;     // 1=init/status 2=read 3=write
  uint32_t addr;
  uint32_t len;
  uint32_t status;  // stub writes 0x600Dxxxx on success, 0xBADxxxxx on failure
  uint32_t result;  // cmd-specific (status register, fail address, ...)
} params_t;

#define P   ((volatile params_t*)0x20020000u)
#define BUF ((volatile uint8_t*)0x20000000u)

static inline void dly(void){ for(volatile int i=0;i<6;i++); }

static void pad(int pin, uint32_t v){ REG(PADS_BANK0 + 4 + 4*pin) = v; REG(IO_BANK0 + 8*pin + 4) = 5; }

static void gpio_setup(void){
  REG(RESETS_CLR) = (1u<<5) | (1u<<8);              // IO_BANK0, PADS_BANK0 out of reset
  while ((REG(RESETS + 8) & ((1u<<5)|(1u<<8))) != ((1u<<5)|(1u<<8))) ;
  OUT_SET = (1u<<PIN_EE_CS) | (1u<<PIN_EXP_CS);      // both chip-selects high before enabling
  OUT_CLR = (1u<<PIN_SCK) | (1u<<PIN_MOSI);
  pad(PIN_EE_CS, 0x52); pad(PIN_EXP_CS, 0x52); pad(PIN_SCK, 0x52); pad(PIN_MOSI, 0x52);
  pad(PIN_MISO, 0x4A);                                // input enable + pull-up
  OE_SET = (1u<<PIN_EE_CS) | (1u<<PIN_EXP_CS) | (1u<<PIN_SCK) | (1u<<PIN_MOSI);
  OE_CLR = (1u<<PIN_MISO);
}

static uint8_t xfer(uint8_t o){
  uint8_t in = 0;
  for (int b=7;b>=0;b--){
    if (o & (1u<<b)) OUT_SET = 1u<<PIN_MOSI; else OUT_CLR = 1u<<PIN_MOSI;
    dly(); OUT_SET = 1u<<PIN_SCK; dly();
    in = (uint8_t)((in<<1) | ((GPIO_IN >> PIN_MISO) & 1u));
    OUT_CLR = 1u<<PIN_SCK;
  }
  return in;
}
static inline void sel(void){ OUT_CLR = 1u<<PIN_EE_CS; dly(); }
static inline void desel(void){ dly(); OUT_SET = 1u<<PIN_EE_CS; dly(); dly(); }

static uint8_t rdsr(void){ sel(); xfer(0x05); uint8_t s = xfer(0); desel(); return s; }

static void ee_read(uint32_t a, uint32_t n, volatile uint8_t *dst){
  sel(); xfer(0x03); xfer((uint8_t)(a>>8)); xfer((uint8_t)a);
  for (uint32_t i=0;i<n;i++) dst[i] = xfer(0);
  desel();
}

static int wait_ready(void){
  for (uint32_t t=0; t<200000; t++) if (!(rdsr() & 1u)) return 1;   // ~>20 ms
  return 0;
}

// Page writes in 16-byte aligned chunks (every 25xx part has pages of at least 16 bytes).
static uint32_t ee_write(uint32_t a, uint32_t n, volatile const uint8_t *src){
  uint32_t i = 0;
  while (i < n){
    uint32_t cur = a + i, room = 16 - (cur & 15), chunk = (n - i < room) ? n - i : room;
    sel(); xfer(0x06); desel();                                   // WREN
    sel(); xfer(0x02); xfer((uint8_t)(cur>>8)); xfer((uint8_t)cur);
    for (uint32_t k=0;k<chunk;k++) xfer(src[i+k]);
    desel();
    if (!wait_ready()) return 0x80000000u | cur;
    i += chunk;
  }
  // verify
  for (uint32_t k=0;k<n;k++){
    uint8_t v; ee_read(a+k, 1, &v);
    if (v != src[k]) return 0x40000000u | (a+k);
  }
  return 0;
}

__attribute__((section(".entry"), used))
void entry(void){
  if (P->magic != 0x56574545u){ P->status = 0xBAD00000u; return; }
  gpio_setup();
  uint32_t c = P->cmd;
  if (c == 1){ P->result = rdsr(); P->status = 0x600D0001u; }
  else if (c == 2){
    if (P->len > 0x10000u){ P->status = 0xBAD00002u; return; }
    ee_read(P->addr & 0xffffu, P->len, BUF); P->status = 0x600D0002u;
  }
  else if (c == 3){
    uint8_t s = rdsr();
    if (s & 0x0Cu){ P->result = s; P->status = 0xBAD0B000u; return; }   // block-protect bits set
    if (P->len > 4096u){ P->status = 0xBAD00003u; return; }
    uint32_t r = ee_write(P->addr & 0xffffu, P->len, BUF);
    P->result = r; P->status = r ? 0xBAD00004u : 0x600D0003u;
  }
  else P->status = 0xBAD000FFu;
  OUT_SET = 1u<<PIN_EE_CS;
}
