// ESP32-S3 SuperMini, USB HW CDC. WP# input only. No output to monitor.
#include <Arduino.h>
#include "driver/gpio.h"
#include "driver/pulse_cnt.h"
#include "esp_timer.h"
#include "soc/gpio_reg.h"
constexpr gpio_num_t WP=GPIO_NUM_4;
struct Edge { int64_t us; uint32_t level; };
static volatile Edge events[1024];
static volatile uint32_t head=0,tail=0,lost=0;
static pcnt_unit_handle_t unit;
static pcnt_channel_handle_t chan;
static inline uint32_t IRAM_ATTR levelNow(){return (REG_READ(GPIO_IN_REG)>>4)&1;}
void IRAM_ATTR changed(void*){
  uint32_t level=levelNow();
  int64_t t=esp_timer_get_time();
  uint32_t i=head,next=(i+1)&1023;
  if(next==tail){lost=lost+1;return;}
  events[i].us=t;events[i].level=level;
  head=next;
}
void rainbow(){
  static uint32_t last=0;
  static unsigned phase=0;
  if(millis()-last<20)return;
  last=millis();
  uint8_t rgb[3]={};
  unsigned k=phase/160, n=phase%160;
  rgb[k]=(160-n)*48/160;
  rgb[(k+1)%3]=n*48/160;
  rgbLedWrite(48,rgb[0],rgb[1],rgb[2]);
  phase=(phase+1)%480;
}
void setup(){
  Serial.begin(115200);
  pcnt_unit_config_t u={};
  u.low_limit=-30000;u.high_limit=30000;u.flags.accum_count=1;
  ESP_ERROR_CHECK(pcnt_new_unit(&u,&unit));
  ESP_ERROR_CHECK(pcnt_unit_add_watch_point(unit,30000));
  ESP_ERROR_CHECK(pcnt_unit_add_watch_point(unit,-30000));
  pcnt_chan_config_t c={};
  c.edge_gpio_num=WP;c.level_gpio_num=-1;
  ESP_ERROR_CHECK(pcnt_new_channel(unit,&c,&chan));
  ESP_ERROR_CHECK(pcnt_channel_set_edge_action(chan,PCNT_CHANNEL_EDGE_ACTION_INCREASE,PCNT_CHANNEL_EDGE_ACTION_INCREASE));
  ESP_ERROR_CHECK(gpio_set_direction(WP,GPIO_MODE_INPUT));
  ESP_ERROR_CHECK(gpio_set_pull_mode(WP,GPIO_FLOATING));
  ESP_ERROR_CHECK(gpio_set_intr_type(WP,GPIO_INTR_ANYEDGE));
  ESP_ERROR_CHECK(gpio_install_isr_service(ESP_INTR_FLAG_IRAM));
  ESP_ERROR_CHECK(gpio_isr_handler_add(WP,changed,nullptr));
  ESP_ERROR_CHECK(pcnt_unit_enable(unit));
  ESP_ERROR_CHECK(pcnt_unit_clear_count(unit));
  ESP_ERROR_CHECK(pcnt_unit_start(unit));
}
void loop(){
  rainbow();
  static bool connected=false;
  static uint32_t last=0,seen=0;
  static int64_t prev=-1;
  static int prior=-1;
  bool online=bool(Serial);
  if(online&&!connected){
    Serial.println("WPscope v1 GPIO4 floating input | rainbow GPIO48 | time in us");
    last=millis()-2000;prev=-1;prior=-1;
  }
  connected=online;
  for(int n=0;n<32 && tail!=head;n++){
    uint32_t i=tail;
    int64_t t=events[i].us; int lv=events[i].level;
    tail=(i+1)&1023;seen++;
    if(online){
      Serial.printf("EDGE t_us=%lld WP=%d", (long long)t,lv);
      if(prev>=0 && prior!=lv)Serial.printf(" %s_us=%lld",prior?"HIGH":"LOW",(long long)(t-prev));
      if(prior==lv)Serial.print(" missed_edge?");
      Serial.println();
    }
    prev=t;prior=lv;
  }
  if(online && millis()-last>=2000){
    last=millis();int hw=0;pcnt_unit_get_count(unit,&hw);
    Serial.printf("STATUS ms=%lu WP=%u hw=%d seen=%u lost=%u\n",(unsigned long)last,(unsigned)levelNow(),hw,(unsigned)seen,(unsigned)lost);
  }
  delay(1);
}
