import { AppShell } from "@/components/app-shell";
import { UsersScreen } from "@/features/users/users-screen";

export default function UsersPage() {
  return (
    <AppShell>
      <UsersScreen />
    </AppShell>
  );
}
