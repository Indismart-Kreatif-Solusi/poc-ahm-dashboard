/**
 * Layout halaman autentikasi (login).
 *
 * Sengaja terpisah dari `(app)` supaya tidak memakai sidebar/header dashboard:
 * layar penuh dengan latar `--background` dan card di tengah.
 */
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background px-4 py-10">
      {children}
    </div>
  );
}
