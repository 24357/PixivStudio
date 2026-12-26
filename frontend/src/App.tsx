import { lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";

const AuthorsPage = lazy(() =>
  import("./pages/AuthorsPage").then((module) => ({ default: module.AuthorsPage })),
);
const DownloadsPage = lazy(() =>
  import("./pages/DownloadsPage").then((module) => ({
    default: module.DownloadsPage,
  })),
);
const FeedPage = lazy(() =>
  import("./pages/FeedPage").then((module) => ({ default: module.FeedPage })),
);
const FollowingPage = lazy(() =>
  import("./pages/FollowingPage").then((module) => ({
    default: module.FollowingPage,
  })),
);
const LibraryPage = lazy(() =>
  import("./pages/LibraryPage").then((module) => ({
    default: module.LibraryPage,
  })),
);
const MediaLibraryPage = lazy(() =>
  import("./pages/MediaLibraryPage").then((module) => ({
    default: module.MediaLibraryPage,
  })),
);
const RankingPage = lazy(() =>
  import("./pages/RankingPage").then((module) => ({
    default: module.RankingPage,
  })),
);
const SearchPage = lazy(() =>
  import("./pages/SearchPage").then((module) => ({
    default: module.SearchPage,
  })),
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((module) => ({
    default: module.SettingsPage,
  })),
);
const HelpPage = lazy(() =>
  import("./pages/HelpPage").then((module) => ({
    default: module.HelpPage,
  })),
);
const BookmarksPage = lazy(() =>
  import("./pages/BookmarksPage").then((module) => ({
    default: module.BookmarksPage,
  })),
);
const UgoiraPage = lazy(() =>
  import("./pages/UgoiraPage").then((module) => ({ default: module.UgoiraPage })),
);
const WallpaperPage = lazy(() =>
  import("./pages/WallpaperPage").then((module) => ({
    default: module.WallpaperPage,
  })),
);

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<AuthorsPage />} />
        <Route path="/authors" element={<AuthorsPage />} />
        <Route path="/author/:authorId" element={<AuthorsPage />} />
        <Route path="/downloads" element={<DownloadsPage />} />
        <Route path="/ugoira" element={<UgoiraPage />} />
        <Route path="/following" element={<FollowingPage />} />
        <Route path="/feed" element={<FeedPage />} />
        <Route path="/rankings" element={<RankingPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/library/images" element={<MediaLibraryPage />} />
        <Route path="/library" element={<LibraryPage />} />
        <Route path="/wallpaper" element={<WallpaperPage />} />
        <Route path="/bookmarks" element={<BookmarksPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/settings/help" element={<HelpPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
