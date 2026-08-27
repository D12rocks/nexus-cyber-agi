// 1. Advanced Scroll Reveal
const observer = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    if(entry.isIntersecting) {
      entry.target.classList.add("active");
    }
  });
}, { threshold: 0.15, rootMargin: "0px" });
document.querySelectorAll(".reveal").forEach(el => observer.observe(el));

// 2. Navbar shrink & offset
window.addEventListener("scroll", () => {
  const nav = document.querySelector("nav");
  if(window.scrollY > 50) {
    nav.classList.add("scrolled");
  } else {
    nav.classList.remove("scrolled");
  }
});

// 3. Modals
window.openModal = function(id, e) {
  if (e) e.preventDefault();
  document.getElementById(id).classList.add("active");
  document.body.style.overflow = "hidden";
}
window.closeModal = function(id) {
  document.getElementById(id).classList.remove("active");
  document.body.style.overflow = "auto";
}

// 4. Accordion Logic
window.toggleAcc = function(el) {
  document.querySelectorAll(".acc-item").forEach(item => {
    if(item !== el) item.classList.remove("active");
  });
  el.classList.toggle("active");
}

// 5. SVG Performance Chart Simulation
window.simulateData = function(mode) {
  document.querySelectorAll(".chart-btn").forEach(btn => btn.classList.remove("active"));
  event.target.classList.add("active");
  const nexusPath = document.getElementById("nexus-line");
  const nexusFill = document.getElementById("nexus-fill");
  let dVal, dFill;
  
  if(mode === 'bull') {
    dVal = "M 50 250 C 150 220 250 100 400 80 S 600 120 750 50";
    dFill = "M 50 250 C 150 220 250 100 400 80 S 600 120 750 50 L 750 250 Z";
  } else if(mode === 'bear') {
    dVal = "M 50 250 C 150 220 250 150 400 130 S 600 100 750 90";
    dFill = "M 50 250 C 150 220 250 150 400 130 S 600 100 750 90 L 750 250 Z";
  } else if(mode === 'sideways') {
    dVal = "M 50 250 C 150 240 250 180 400 160 S 600 150 750 110";
    dFill = "M 50 250 C 150 240 250 180 400 160 S 600 150 750 110 L 750 250 Z";
  }
  nexusPath.setAttribute("d", dVal);
  nexusFill.setAttribute("d", dFill);
}

// 6. Performant Ambient Cursor Glow
const glow = document.getElementById("cursor-glow");
let mouseX = 0, mouseY = 0;
let glowX = 0, glowY = 0;
window.addEventListener("mousemove", (e) => {
  mouseX = e.clientX; mouseY = e.clientY;
});
function animateGlow() {
  glowX += (mouseX - glowX) * 0.1;
  glowY += (mouseY - glowY) * 0.1;
  glow.style.transform = `translate3d(${glowX}px, ${glowY}px, 0) translate(-50%, -50%)`;
  requestAnimationFrame(animateGlow);
}
animateGlow();


// 7. NEW: Typewriter Terminal Effect
const textObj = "Initiating core routines...\n> Target: NSE Data Stream\n> Loading SHAP model...\n> Execution Ready.";
let i = 0;
const tw = document.getElementById("typewriter");
if(tw) {
  function typeWriter() {
    if (i < textObj.length) {
      if(textObj.charAt(i) === '\n') {
        tw.innerHTML += "<br/>";
      } else {
        tw.innerHTML += textObj.charAt(i);
      }
      i++;
      setTimeout(typeWriter, 50);
    }
  }
  // Start typewriter after brief delay
  setTimeout(typeWriter, 1000);
}

// 8. AGENTIC FEATURE: Live Data Hooking
const container = document.getElementById("logs-container");
const ticker = document.getElementById("market-ticker");
const statusText = document.getElementById("system-status-text");
const statusDot = document.getElementById("system-color-dot");

let latestCycle = -1;

async function fetchAgentData() {
  try {
    const response = await fetch('../nutana_alpha_report.json');
    if(!response.ok) return;
    const data = await response.json();
    
    // Update System Status (VIX-based)
    if(statusText) {
      statusText.innerText = `NEXUS SYSTEM: ${data.trading_mode}`;
      if(data.trading_mode === 'LOCKED' || data.trading_mode === 'SELL_ONLY') {
        statusDot.style.background = '#ff003c';
        statusDot.style.boxShadow = '0 0 10px #ff003c';
      } else if (data.trading_mode === 'CAUTIOUS_BUY') {
        statusDot.style.background = 'var(--gold)';
        statusDot.style.boxShadow = '0 0 10px var(--gold)';
      } else {
        statusDot.style.background = '#00f0ff';
        statusDot.style.boxShadow = '0 0 10px #00f0ff';
      }
    }
    
    // Update animated ticker
    if(ticker) {
      ticker.innerHTML = `
        <div class="ticker-item"><span class="ticker-symbol">INDIA VIX</span> <span class="${data.vix > 20 ? 'ticker-down' : 'ticker-up'}">${data.vix > 20 ? '▲' : '▼'} ${data.vix}</span></div>
        <div class="ticker-item"><span class="ticker-symbol">N.E.X.U.S SIGNAL</span> <span class="ticker-up">ACTIVE</span></div>
        <div class="ticker-item"><span class="ticker-symbol">AGENT MODE</span> <span class="ticker-up">${data.trading_mode}</span></div>
        <div class="ticker-item"><span class="ticker-symbol">CYCLES COMPLETED</span> <span class="ticker-up">${data.cycle}</span></div>
      `;
    }

    // Only add logs if it's a new cycle
    if(data.cycle > latestCycle && container) {
       latestCycle = data.cycle;
       const allSignals = [...(data.buy_candidates || []), ...(data.sell_candidates || [])];
       
       allSignals.forEach(sig => {
         const timeStr = data.timestamp ? data.timestamp.split('T')[1].substring(0, 8) : new Date().toLocaleTimeString();
         const sym = sig.symbol;
         const action = sig.action;
         const sideClass = action === "BUY" ? "buy" : "sell";
         const conf = (sig.ai_score || sig.confidence_score*10 || 5.0).toFixed(1) + "/10";
         const rat = (sig.catalyst || sig.analysis || "Neural confidence threshold met").substring(0, 60) + "...";

         const html = `
           <div class="log-row">
             <div class="l-time">${timeStr}</div>
             <div class="l-sym">${sym}</div>
             <div class="l-side ${sideClass}">${action}</div>
             <div class="l-conf">${conf}</div>
             <div class="l-expl">${rat}</div>
           </div>
         `;
         container.insertAdjacentHTML('afterbegin', html);
       });
       
       // keep max 20 log rows
       while (container.children.length > 20) {
         container.removeChild(container.lastChild);
       }
    }
  } catch(e) {
    console.log("Agent backend offline or polling failed.", e);
  }
  
  // Poll every 5 seconds
  setTimeout(fetchAgentData, 5000);
}

// Start live data engine
fetchAgentData();

// 9. NEW: Billing Toggle logic
let isAnnual = false;
window.toggleBilling = function() {
  isAnnual = !isAnnual;
  const switchEl = document.querySelector(".switch");
  const lMonthly = document.getElementById("label-monthly");
  const lAnnual = document.getElementById("label-annual");
  
  if(isAnnual) {
    switchEl.classList.add("annual-active");
    lMonthly.classList.remove("active");
    lAnnual.classList.add("active");
  } else {
    switchEl.classList.remove("annual-active");
    lMonthly.classList.add("active");
    lAnnual.classList.remove("active");
  }
  
  // Update prices
  document.querySelectorAll(".price-val").forEach(el => {
    // animate numbers out and in via CSS manually or instantly update
    el.style.opacity = 0;
    setTimeout(() => {
      el.innerText = isAnnual ? el.getAttribute("data-annual") : el.getAttribute("data-monthly");
      el.style.opacity = 1;
    }, 200);
  });
}

// 10. NEW: Performant 3D Card Hover Tilt
const tiltCards = document.querySelectorAll(".tilt-card");
tiltCards.forEach(card => {
  card.addEventListener("mousemove", (e) => {
    const rect = card.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const xPct = (x / rect.width - 0.5) * 2; // -1 to 1
    const yPct = (y / rect.height - 0.5) * 2; // -1 to 1
    
    // Very subtle tilt (max 5 degrees)
    card.style.transform = `perspective(1000px) rotateX(${-yPct * 5}deg) rotateY(${xPct * 5}deg) scale3d(1.02, 1.02, 1.02)`;
  });
  card.addEventListener("mouseleave", () => {
    card.style.transform = `perspective(1000px) rotateX(0) rotateY(0) scale3d(1, 1, 1)`;
  });
});

// Removed Memory dump stream.
