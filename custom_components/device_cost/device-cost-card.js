// Device Cost dashboard card. All entity data is inserted as text.
(() => {
  const tag = "device-cost-card";
  if (customElements.get(tag)) return;
  const findSummary = hass => Object.keys(hass?.states || {}).find(id =>
    id.startsWith("sensor.") && Array.isArray(hass.states[id].attributes.top_five)
    && "appliance_count" in hass.states[id].attributes);
  class DeviceCostCard extends HTMLElement {
    static getStubConfig(hass) { return {entity: findSummary(hass) || ""}; }
    static getConfigForm() {
      return {schema: [
        {name:"entity", required:true, selector:{entity:{domain:"sensor",integration:"device_cost"}}},
        {name:"title", selector:{text:{}}}
      ]};
    }
    constructor() {
      super();
      this.attachShadow({mode:"open"});
      this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;--accent:var(--primary-color,#067f85);--muted:var(--secondary-text-color,#66747e)}
        ha-card{display:block;padding:20px;color:var(--primary-text-color,#172730);font-variant-numeric:tabular-nums;container-type:inline-size}
        [hidden]{display:none!important}
        header,.line,.rank,.budget{display:flex;align-items:center;justify-content:space-between;gap:10px}
        header{margin-bottom:20px}h2,h3{margin:0;line-height:1.25}
        h2{font-size:18px;font-weight:600;overflow-wrap:anywhere}
        h3{font-size:14px;font-weight:600;margin:20px 0 10px}
        small,.label,.budget,#message{font-size:13px;color:var(--muted);line-height:1.5}
        .live{border-radius:18px;background:color-mix(in srgb,var(--accent) 11%,transparent);color:var(--primary-text-color);padding:6px 10px;display:flex;align-items:center;gap:5px;white-space:nowrap;font-size:13px;font-weight:600}
        ha-icon{--mdc-icon-size:17px;color:var(--accent)}
        .line{align-items:end;flex-wrap:wrap}
        strong{display:block;font-size:clamp(26px,9cqw,38px);font-weight:600;letter-spacing:-.035em;overflow-wrap:anywhere}
        .forecast{text-align:right;font-size:19px;font-weight:500}
        .forecast small{font-weight:400;display:block}
        .track{margin:14px 0 7px;height:8px;background:var(--divider-color,#e3ebee);border-radius:8px;overflow:hidden}
        #fill{height:100%;border-radius:inherit;background:var(--accent)}
        .over #fill{background:var(--error-color,#c04737)}.over #left{color:var(--error-color,#c04737)}
        .stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-top:18px;padding:14px 0;border-block:1px solid var(--divider-color,#e3ebee)}
        .stats b{font-weight:500;font-size:16px;display:block;overflow-wrap:anywhere}
        .rank{padding:7px 0;display:grid;grid-template-columns:18px minmax(0,1fr) 24% auto;font-size:14px}
        .rank span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .rank i{height:6px;border-radius:5px;background:var(--accent);display:block}
        .rank b{font-weight:500;text-align:right}
        footer{margin-top:12px;font-size:12px;color:var(--muted)}
        @container(max-width:330px){.rank{grid-template-columns:14px minmax(0,1fr) 16% auto;gap:6px}.stats b{font-size:14px}h2{font-size:16px}.forecast{font-size:16px}.stats small{font-size:12px}}
      </style>
      <ha-card>
        <header><h2 id="title"></h2><div class="live" id="live"><ha-icon icon="mdi:flash"></ha-icon><span id="hourly"></span></div></header>
        <div id="message" hidden></div>
        <div id="content">
          <div class="line"><div><div class="label">This month</div><strong id="month"></strong></div>
            <div class="forecast"><small>Projected total</small><span id="forecast"></span></div></div>
          <div id="budget"><div class="track"><div id="fill"></div></div><div class="budget"><span id="limit"></span><span id="left"></span></div></div>
          <div class="stats"><div><small>Today</small><b id="today"></b></div><div><small>This week</small><b id="week"></b></div><div><small>Per kWh</small><b id="rate"></b></div></div>
          <h3>Highest costs this month</h3><div id="ranks"></div><footer id="foot"></footer>
        </div>
      </ha-card>`;
    }
    setConfig(config) { this.config = config; this.previous = null; if(this._hass) this.hass=this._hass; }
    getCardSize() { return 8; }
    set hass(hass) {
      this._hass=hass;
      if (!this.config) return;
      const state=hass.states[this.config.entity || findSummary(hass)];
      if (state && state===this.previous) return;
      this.previous=state;
      const el=id=>this.shadowRoot.getElementById(id);
      const put=(id,text)=>{el(id).textContent=text;};
      put("title",this.config.title || "Electricity costs");
      const a=state?.attributes;
      const valid=Array.isArray(a?.top_five) && Number.isFinite(Number(state.state));
      el("message").hidden=valid;
      el("content").hidden=el("live").hidden=!valid;
      if(!valid){put("message",state ? "Cost summary unavailable. Check the selected summary sensor." : "Select a Device Cost monthly summary sensor.");return;}
      const locale=hass.locale?.language || "en-GB";
      const currency=a.unit_of_measurement || "GBP";
      const format=digits=>new Intl.NumberFormat(locale,{style:"currency",currency,maximumFractionDigits:digits,minimumFractionDigits:2});
      const normal=format(2), precise=format(4);
      const money=(value,detail=false)=>Number.isFinite(value)?(detail?precise:normal).format(value):"—";
      put("month",money(Number(state.state)));
      put("forecast",money(a.projected_month));
      put("hourly",money(a.hourly,true)+"/h");
      put("rate",money(a.rate,true));
      for(const key of ["today","week"]) put(key,money(a[key]));
      el("budget").hidden=!(a.monthly_budget>0);
      el("budget").classList.toggle("over",a.budget_remaining<0);
      el("fill").style.width=Math.min(100,Math.max(0,a.budget_percent))+"%";
      put("limit",money(a.monthly_budget)+" budget");
      put("left",money(Math.abs(a.budget_remaining))+(a.budget_remaining<0?" over":" left"));
      const max=Math.max(0,...a.top_five.map(item=>Math.abs(item.cost)));
      el("ranks").replaceChildren(...a.top_five.slice(0,5).map((item,i)=>{
        const row=document.createElement("div"); row.className="rank";
        row.innerHTML="<small></small><span></span><div><i></i></div><b></b>";
        row.children[0].textContent=i+1;
        row.children[1].textContent=item.name;
        row.children[1].title=item.source;
        row.querySelector("i").style.width=(max?Math.abs(item.cost)/max*100:0)+"%";
        row.lastChild.textContent=money(item.cost);
        return row;
      }));
      const notes=[a.appliance_count+(a.appliance_count===1?" appliance":" appliances")];
      if(a.projected_month==null) notes.push("Forecast needs 24 measured hours per appliance");
      if(a.rate==null) notes.push("Multiple or unavailable tariffs");
      if(a.hourly==null) notes.push("Live readings incomplete");
      put("foot",notes.join(" · "));
    }
  }
  customElements.define(tag,DeviceCostCard);
  window.customCards=window.customCards||[];
  window.customCards.push({type:tag,name:"Device Cost",description:"Monthly spending, budget and top five appliances",preview:true});
})();
