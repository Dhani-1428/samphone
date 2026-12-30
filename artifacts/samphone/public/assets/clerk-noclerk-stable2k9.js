import{a as r,j as e}from"./react-sVsCwg5q.js";
const N=function(){return null};
function useAuth(){return{isSignedIn:!1,isLoaded:!0,userId:null,sessionId:null,orgId:null,getToken:async()=>null,signOut:async()=>null}}
function useUser(){return{isLoaded:!0,isSignedIn:!1,user:null}}
function useClerk(){return{loaded:!0,signOut:async()=>({}),redirectToSignIn:()=>{},redirectToSignUp:()=>{},openSignIn:()=>{},openSignUp:()=>{}}}
function ClerkProvider(t){return t&&t.children!=null?t.children:null}
function SignUp(){return null}
function SignIn(){return null}
function AuthenticateWithRedirectCallback(){return null}
function SignedIn(){return null}
function SignedOut(t){return t&&t.children!=null?t.children:null}
function UserButton(){return null}
function Protect(t){return t&&t.children!=null?t.children:null}
export{useAuth,useUser,useClerk,ClerkProvider,SignUp,SignIn,AuthenticateWithRedirectCallback,SignedIn,SignedOut,UserButton,Protect,N as default};
