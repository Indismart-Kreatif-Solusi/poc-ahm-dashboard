export type NotificationSeverity = "danger" | "warning" | "info";

export type AppNotification = {
  id: string;
  title: string;
  message: string;
  time: string;
  read: boolean;
  severity: NotificationSeverity;
};
