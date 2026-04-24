// PWA Install Prompt Handler
let deferredPrompt;

window.addEventListener('beforeinstallprompt', (e) => {
  // Prevent the mini-infobar from appearing on mobile
  e.preventDefault();
  // Stash the event so it can be triggered later
  deferredPrompt = e;
  // Show install button
  showInstallButton();
});

function showInstallButton() {
  // Check if install button already exists
  if (document.getElementById('pwa-install-btn')) {
    return;
  }
  
  // Create install button
  const installBtn = document.createElement('button');
  installBtn.id = 'pwa-install-btn';
  installBtn.className = 'pwa-install-btn';
  installBtn.innerHTML = '📱 Install App';
  installBtn.onclick = installPWA;
  
  // Add to top bar or appropriate location
  const topBar = document.querySelector('.top-bar');
  if (topBar) {
    const topBarRight = topBar.querySelector('.top-bar-right') || topBar.querySelector('div:last-child');
    if (topBarRight) {
      topBarRight.insertBefore(installBtn, topBarRight.firstChild);
    } else {
      // Fallback: add to body
      installBtn.style.cssText += 'position: fixed; top: 10px; right: 10px; z-index: 10000;';
      document.body.appendChild(installBtn);
    }
  }
}

async function installPWA() {
  if (!deferredPrompt) {
    alert('App installation is not available on this device.');
    return;
  }
  
  // Show the install prompt
  deferredPrompt.prompt();
  
  // Wait for the user to respond to the prompt
  const { outcome } = await deferredPrompt.userChoice;
  
  if (outcome === 'accepted') {
    console.log('User accepted the install prompt');
    // Hide install button
    const installBtn = document.getElementById('pwa-install-btn');
    if (installBtn) {
      installBtn.style.display = 'none';
    }
  } else {
    console.log('User dismissed the install prompt');
  }
  
  // Clear the deferredPrompt
  deferredPrompt = null;
}

// Check if app is already installed
window.addEventListener('appinstalled', () => {
  console.log('PWA was installed');
  deferredPrompt = null;
  const installBtn = document.getElementById('pwa-install-btn');
  if (installBtn) {
    installBtn.style.display = 'none';
  }
});

