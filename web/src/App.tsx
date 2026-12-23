// Decides what to show: the welcome page, the three questions, or the planner.
import { useEffect, useState } from "react";
import { getProfile, type Profile, saveProfile } from "./api";
import { onSignInChange, type SignIn, startSignIn } from "./auth";
import { Planner } from "./Planner";
import { ALL_TAGS } from "./text";
import { Logo } from "./ui/icons";
import { Welcome } from "./Welcome";
import { Wizard } from "./Wizard";

const NEW: Profile = { name: "", ranking: ALL_TAGS, limit: 0.2, saved: false };

// Without Docker there is no sign-in and nothing to save in. Then the answers stay in this tab.
const inThisTab = {
  load: async (): Promise<Profile> => JSON.parse(sessionStorage.getItem("answers") ?? "null") ?? NEW,
  save: async (p: Profile): Promise<unknown> => sessionStorage.setItem("answers", JSON.stringify(p)),
};
const onTheServer = { load: getProfile, save: saveProfile };

export function App() {
  const [account, setAccount] = useState<SignIn | null>(null); // null: we don't know yet
  const [profile, setProfile] = useState<Profile | null>(null);
  const [trouble, setTrouble] = useState("");

  useEffect(() => {
    onSignInChange(setAccount);
    void startSignIn().then(setAccount);
  }, []);

  const outside = account?.possible === true && !account.person;
  const answers = account?.possible ? onTheServer : inThisTab;
  const who = account?.person?.email;
  useEffect(() => {
    setProfile(null); setTrouble("");
    if (!account || outside) return;
    answers.load().then(setProfile).catch((problem: Error) => { // still useful without them, but say so, and don't ask everything again
      setProfile({ ...NEW, saved: true }); setTrouble(`${problem.message} Until then the fastest route comes first.`);
    });
  }, [account === null, outside, who]); // not on every new token, which comes every few minutes

  if (outside) return <Welcome />;
  if (!account || !profile) return <main className="wait"><Logo /></main>;
  const save = async (p: Profile) => { await answers.save(p); setProfile({ ...p, saved: true }); setTrouble(""); };
  return profile.saved ? <Planner account={account} profile={profile} trouble={trouble} onSave={save} /> : <Wizard guest={!account.person} onSave={save} />;
}
