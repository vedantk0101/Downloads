// Firebase Web SDK loaded as official ES modules from Google's CDN.
// This keeps the starter ZIP installable without a prebuilt node_modules directory.
const [{ initializeApp }, authSdk] = await Promise.all([
  import('https://www.gstatic.com/firebasejs/11.1.0/firebase-app.js'),
  import('https://www.gstatic.com/firebasejs/11.1.0/firebase-auth.js'),
]);
const firebaseConfig = {
  apiKey: 'AIzaSyCugx-sk5icS4CMZhqVKzfy7SSit6HTar0',
  authDomain: 'harness-d310b.firebaseapp.com',
  projectId: 'harness-d310b',
  storageBucket: 'harness-d310b.firebasestorage.app',
  messagingSenderId: '757596380738',
  appId: '1:757596380738:web:7073696af230232ef357db',
  measurementId: 'G-775MVBN13Y',
};
const app = initializeApp(firebaseConfig);
export const auth = authSdk.getAuth(app);
export const googleProvider = new authSdk.GoogleAuthProvider();
export const appleProvider = new authSdk.OAuthProvider('apple.com');
export const {
  onAuthStateChanged, createUserWithEmailAndPassword, signInWithEmailAndPassword,
  signInWithPopup, sendEmailVerification, sendPasswordResetEmail, updateProfile,
  reload, signOut,
} = authSdk;
