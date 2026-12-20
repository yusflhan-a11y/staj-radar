import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import React from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AppConfigProvider } from "@/context/AppConfigContext";
import { AuthProvider } from "@/context/AuthContext";
import { BookmarksProvider } from "@/context/BookmarksContext";
import { NotificationsProvider } from "@/context/NotificationsContext";
import { ThemeProvider, useTheme } from "@/theme/ThemeContext";

function RootNavigator() {
  const { resolvedTheme, colors } = useTheme();
  return (
    <>
      <StatusBar style={resolvedTheme === "dark" ? "light" : "dark"} />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: colors.surface },
          headerTintColor: colors.ink,
          headerShadowVisible: false,
          contentStyle: { backgroundColor: colors.bg },
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen
          name="job/[id]"
          options={{
            title: "İlan Detayı",
            headerBackTitle: "Geri",
          }}
        />
      </Stack>
    </>
  );
}

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <ThemeProvider>
        <AppConfigProvider>
          <AuthProvider>
            <BookmarksProvider>
              <NotificationsProvider>
                <RootNavigator />
              </NotificationsProvider>
            </BookmarksProvider>
          </AuthProvider>
        </AppConfigProvider>
      </ThemeProvider>
    </SafeAreaProvider>
  );
}
