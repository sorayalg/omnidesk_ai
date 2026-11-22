let audioContext;

export async function unlockReminderSound() {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) return false;
  try {
    audioContext ||= new AudioContextClass();
    if (audioContext.state !== "running") await audioContext.resume();
    return audioContext.state === "running";
  } catch {
    return false;
  }
}

export function playReminderSound() {
  if (!audioContext || audioContext.state !== "running") return false;
  try {
    const now = audioContext.currentTime;
    [0, 0.22].forEach((offset) => {
      const oscillator = audioContext.createOscillator();
      const gain = audioContext.createGain();
      oscillator.type = "sine";
      oscillator.frequency.value = offset ? 880 : 660;
      gain.gain.setValueAtTime(0.0001, now + offset);
      gain.gain.exponentialRampToValueAtTime(0.16, now + offset + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + offset + 0.2);
      oscillator.connect(gain);
      gain.connect(audioContext.destination);
      oscillator.start(now + offset);
      oscillator.stop(now + offset + 0.21);
    });
    return true;
  } catch {
    return false;
  }
}
