import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "./App";
import type { Book, Loan } from "./api";

const book: Book = {
  id: 1,
  isbn: "9787000000001",
  title: "山海之间·0001",
  author: "林知远",
  category: "literature",
  category_name: "文学",
  total_copies: 4,
  available_copies: 2,
};

const loan: Loan = {
  id: 45001,
  book_id: 1,
  reader_id: 1,
  book_title: "山海之间·0001",
  reader_name: "馆务管理员",
  status: "active",
  borrowed_at: "2026-12-26",
  due_at: "2027-01-09",
  returned_at: null,
  reserved_at: null,
  renewed_count: 1,
  fine_cents: 0,
  queue_position: null,
};

describe("借阅迁移台首屏", () => {
  it("渲染中文标题、馆藏书目与借阅记录", () => {
    render(<App initialBooks={[book]} initialLoans={[loan]} />);
    expect(screen.getByRole("heading", { name: "云栖图书馆 · 借阅迁移台" })).toBeTruthy();
    expect(screen.getAllByText("山海之间·0001")).toHaveLength(2);
    expect(screen.getByText("借阅中")).toBeTruthy();
    expect(screen.getByText("2 / 4")).toBeTruthy();
  });

  it("未登录时显示中文登录表单且依赖为空时显示空态", () => {
    localStorage.clear();
    render(<App initialBooks={[]} initialLoans={[]} />);
    expect(screen.getByRole("form", { name: "登录" })).toBeTruthy();
    expect(screen.getByText("暂无书目数据")).toBeTruthy();
    expect(screen.getByText("暂无借阅数据")).toBeTruthy();
  });
});
