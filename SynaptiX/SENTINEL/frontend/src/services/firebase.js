import { initializeApp } from "firebase/app";

import {
  getAuth,
  GoogleAuthProvider,
  OAuthProvider,
  onAuthStateChanged,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signInWithPopup,
  sendEmailVerification,
  sendPasswordResetEmail,
  updateProfile,
  reload,
  signOut
} from "firebase/auth";

const firebaseConfig = {
  apiKey: "AIzaSyCugx-sk5icS4CMZhqVKzfy7SSit6HTar0",
  authDomain: "harness-d310b.firebaseapp.com",
  projectId: "harness-d310b",
  storageBucket: "harness-d310b.firebasestorage.app",
  messagingSenderId: "757596380738",
  appId: "1:757596380738:web:7073696af230232ef357db",
  measurementId: "G-775MVBN13Y"
};

const app = initializeApp(firebaseConfig);

export const auth = getAuth(app);
export const googleProvider = new GoogleAuthProvider();
export const appleProvider = new OAuthProvider("apple.com");

export {
  onAuthStateChanged,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signInWithPopup,
  sendEmailVerification,
  sendPasswordResetEmail,
  updateProfile,
  reload,
  signOut
};
