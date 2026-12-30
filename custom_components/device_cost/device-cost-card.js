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
        #warning{margin-top:14px;padding:9px 12px;border-left:3px solid var(--warning-color,#d97706);background:color-mix(in srgb,var(--warning-color,#d97706) 9%,transparent);font-size:13px;overflow-wrap:anywhere}
        #history{margin-top:18px}
        #history h3{margin:0}
        #readout{font-size:13px;font-weight:500}
        #plot{display:flex;position:relative;height:84px;margin:12px 0 4px}
        #plot:before{content:"";position:absolute;inset-inline:0;top:var(--zero);border-top:1px solid var(--divider-color,#ccd6dc)}
        #plot button{position:relative;padding:0;flex:1;min-width:0;height:100%;background:none;border:0;cursor:pointer;touch-action:manipulation}
        #plot button:focus-visible{outline:2px solid var(--accent)}
        #plot i{position:absolute;left:12%;width:76%;border-radius:3px;background:var(--accent);opacity:.62}
        #plot .credit{background:var(--warning-color,#c27a19)}
        #plot .gap{background:var(--secondary-text-color,#89929a);opacity:.28}
        #plot button[aria-pressed=true] i,#plot button:hover i{opacity:1;outline:1px solid var(--primary-text-color,#263543)}
        #axis{font-size:11px;color:var(--muted)}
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
          <div id="warning" role="status" hidden></div>
          <section id="history" hidden>
            <div class="line"><h3>Last 30 days</h3><span id="readout" aria-live="polite"></span></div>
            <div id="plot" role="group" aria-label="Daily spend"></div>
            <div id="axis" class="line"><span id="start"></span><span>Today</span></div>
          </section>
          <h3>Highest costs this month</h3><div id="ranks"></div><footer id="foot"></footer>
        </div>
      </ha-card>`;
    }
    setConfig(config) { this.config = config; this.previous = null; if(this._hass) this.hass=this._hass; }
    getCardSize() { return 11; }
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
      const issues=a.issues || [];
      el("warning").hidden=!issues.length;
      put("warning",issues.map(item=>item.name+" · "+item.status.replaceAll("_"," ")).join(" / "));
      const history=a.daily_history || [];
      el("history").hidden=!history.length;
      if(history.length) {
        const plot=el("plot");
        const values=history.map(d=>d.cost ?? 0);
        const high=Math.max(0,...values), low=Math.min(0,...values);
        const scale=76/(high-low || 1);
        const zero=high===low ? 80 : 4+high*scale;
        plot.style.setProperty("--zero",zero+"px");
        const dayLabel=day=>new Date(day.date+"T12:00:00").toLocaleDateString(locale,{day:"numeric",month:"short"});
        put("start",dayLabel(history[0]));
        const selected=history.find(d=>d.date===this.selectedDay) || history.at(-1);
        const describe=day=>dayLabel(day)+" · "+(day.cost==null?"No data":money(day.cost)+(day.count<a.appliance_count?" (partial)":""));
        const choose=day=>{
          this.selectedDay=day.date;
          for(const child of plot.children) child.setAttribute("aria-pressed",String(child.dataset.day===day.date));
          put("readout",describe(day));
        };
        put("readout",describe(selected));
        history.forEach((day,index)=>{
          let button=plot.children[index];
          if(!button){
            button=document.createElement("button");
            button.type="button";
            button.append(document.createElement("i"));
            plot.append(button);
          }
          button.dataset.day=day.date;
          button.title=describe(day);
          button.setAttribute("aria-label",button.title);
          button.setAttribute("aria-pressed",String(selected.date===day.date));
          button.onclick=()=>choose(day);
          button.onpointerenter=event=>{if(event.pointerType==="mouse") choose(day);};
          const bar=button.firstChild;
          const height=Math.max(2,Math.abs(values[index])*scale);
          bar.style.height=height+"px";
          bar.style.top=(day.cost<0?zero:zero-height)+"px";
          bar.className=day.cost==null?"gap":day.cost<0?"credit":"";
        });
        while(plot.children.length>history.length) plot.lastChild.remove();
      }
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
