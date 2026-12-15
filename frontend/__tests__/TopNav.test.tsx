import { render } from "@testing-library/react";
import TopNav from "@/components/TopNav";
jest.mock("@/context/AuthContext", ()=>({ useAuth: ()=>({ isAuthenticated:false }) }));
jest.mock("@/app/providers/LanguageProvider", ()=>({ useLang: ()=>({ lang:"en", setLang: jest.fn() }) }));
test("renders Sign In when logged out", ()=>{
  const { getByText } = render(<TopNav/>);
  expect(getByText(/Sign In/)).toBeInTheDocument();
});
