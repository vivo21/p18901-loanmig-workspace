import { FormEvent, useEffect, useState } from "react";
import { fetchBooks, fetchLoans, type Book, type Loan } from "./api";

type Props = {
  initialBooks?: Book[];
  initialLoans?: Loan[];
};

const statusLabels: Record<Loan["status"], string> = {
  active: "借阅中",
  returned: "已归还",
  reserved: "预约中",
};

export default function App({ initialBooks, initialLoans }: Props) {
  const [books, setBooks] = useState<Book[]>(initialBooks ?? []);
  const [loans, setLoans] = useState<Loan[]>(initialLoans ?? []);
  const [token, setToken] = useState(() => localStorage.getItem("loanmig_token") ?? "");
  const [cardNo, setCardNo] = useState("C0002");
  const [pin, setPin] = useState("reader123");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!token || initialBooks || initialLoans) return;
    Promise.all([fetchBooks(token), fetchLoans(token)])
      .then(([bookPage, loanPage]) => {
        setBooks(bookPage.items);
        setLoans(loanPage.items);
        setMessage("");
      })
      .catch(() => setMessage("数据加载失败，请重新登录"));
  }, [token, initialBooks, initialLoans]);

  async function login(event: FormEvent) {
    event.preventDefault();
    try {
      const response = await fetch(`${import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8231"}/api/session`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ card_no: cardNo, pin }),
      });
      const body = await response.json();
      if (!response.ok) {
        setMessage(body?.error?.message ?? "登录失败");
        return;
      }
      localStorage.setItem("loanmig_token", body.token);
      setToken(body.token);
      setMessage("登录成功");
    } catch {
      setMessage("无法连接新服务");
    }
  }

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", margin: "2rem", maxWidth: 1100 }}>
      <h1>云栖图书馆 · 借阅迁移台</h1>
      <p>新服务：FastAPI 0.115、SQLAlchemy 2.0、Pydantic v2；前端：React 18、Vite 5。</p>
      {!token ? (
        <form onSubmit={login} aria-label="登录">
          <label>
            借书证号
            <input value={cardNo} onChange={(event) => setCardNo(event.target.value)} />
          </label>
          <label style={{ marginLeft: 12 }}>
            口令
            <input type="password" value={pin} onChange={(event) => setPin(event.target.value)} />
          </label>
          <button type="submit" style={{ marginLeft: 12 }}>登录</button>
        </form>
      ) : null}
      {message ? <p role="status">{message}</p> : null}
      <section aria-label="馆藏书目">
        <h2>馆藏书目（{books.length}）</h2>
        {books.length === 0 ? <p>暂无书目数据</p> : (
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr><th style={{ textAlign: "left" }}>书名</th><th style={{ textAlign: "left" }}>作者</th><th style={{ textAlign: "left" }}>分类</th><th style={{ textAlign: "left" }}>可借</th></tr></thead>
            <tbody>
              {books.map((book) => (
                <tr key={book.id}>
                  <td>{book.title}</td><td>{book.author}</td><td>{book.category_name}</td><td>{book.available_copies} / {book.total_copies}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section aria-label="借阅记录">
        <h2>借阅记录（{loans.length}）</h2>
        {loans.length === 0 ? <p>暂无借阅数据</p> : (
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr><th style={{ textAlign: "left" }}>书名</th><th style={{ textAlign: "left" }}>读者</th><th style={{ textAlign: "left" }}>状态</th><th style={{ textAlign: "left" }}>到期日</th><th style={{ textAlign: "left" }}>罚金（分）</th></tr></thead>
            <tbody>
              {loans.map((loan) => (
                <tr key={loan.id}>
                  <td>{loan.book_title}</td><td>{loan.reader_name}</td><td>{statusLabels[loan.status]}</td><td>{loan.due_at ?? "—"}</td><td>{loan.fine_cents}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}
