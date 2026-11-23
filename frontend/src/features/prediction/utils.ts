// "16:35" menjadi 995 (menit sejak 00:00), dipakai sebagai sumbu X angka
export const toMinutes = (time: string) => {
  const [hour, minute] = time.split(":").map(Number);
  return hour * 60 + minute;
};

// 540 menjadi "09"
export const hourTick = (minutes: number) => String(Math.floor(minutes / 60)).padStart(2, "0");