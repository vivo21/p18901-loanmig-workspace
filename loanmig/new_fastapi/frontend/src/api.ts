export type Book = {
  id: number;
  isbn: string;
  title: string;
  author: string;
  category: string;
  category_name: string;
  total_copies: number;
  available_copies: number;
};

export type Loan = {
  id: number;
  book_id: number;
  reader_id: number;
  book_title: string;
  reader_name: string;
  status: "active" | "returned" | "reserved";
  borrowed_at: string | null;
  due_at: string | null;
  returned_at: string | null;
  reserved_at: string | null;
  renewed_count: number;
  fine_cents: number;
  queue_position: number | null;
};

export type Page<T> = {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
};

const baseUrl = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8231";

async function getJson<T>(path: string, token: string): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    throw new Error(`请求失败：${response.status}`);
  }
  return (await response.json()) as T;
}

export function fetchBooks(token: string): Promise<Page<Book>> {
  return getJson<Page<Book>>("/api/books?page=1&page_size=20", token);
}

export function fetchLoans(token: string): Promise<Page<Loan>> {
  return getJson<Page<Loan>>("/api/loans?page=1&page_size=20", token);
}
