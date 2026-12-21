/* 项目统筹中心_本地试用版 (45) · 工程看板、工作簿及编辑组件 */
import React from 'react';
import * as runtime from 'react/jsx-runtime';
import { newEntryId } from './Portal';
import './engineering45.css';
const Access=React.createContext(false);
// 随原文件分发的压缩与解压逻辑。
var at=Uint8Array,la=Uint16Array,zi=Uint32Array,Ci=new at([0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0,0,0,0]),Ei=new at([0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13,0,0]),up=new at([16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15]),g2=function(e,t){for(var a=new la(31),l=0;l<31;++l)a[l]=t+=1<<e[l-1];for(var n=new zi(a[30]),l=1;l<30;++l)for(var r=a[l];r<a[l+1];++r)n[r]=r-a[l]<<5|l;return[a,n]},L2=g2(Ci,2),w2=L2[0],sp=L2[1];w2[28]=258,sp[258]=28;var I2=g2(Ei,0),kS=I2[0],v2=I2[1],Ap=new la(32768);for(Ee=0;Ee<32768;++Ee)Gl=(Ee&43690)>>>1|(Ee&21845)<<1,Gl=(Gl&52428)>>>2|(Gl&13107)<<2,Gl=(Gl&61680)>>>4|(Gl&3855)<<4,Ap[Ee]=((Gl&65280)>>>8|(Gl&255)<<8)>>>1;var Gl,Ee,ul=(function(e,t,a){for(var l=e.length,n=0,r=new la(t);n<l;++n)e[n]&&++r[e[n]-1];var u=new la(t);for(n=0;n<t;++n)u[n]=u[n-1]+r[n-1]<<1;var A;if(a){A=new la(1<<t);var o=15-t;for(n=0;n<l;++n)if(e[n])for(var d=n<<4|e[n],f=t-e[n],p=u[e[n]-1]++<<f,c=p|(1<<f)-1;p<=c;++p)A[Ap[p]>>>o]=d}else for(A=new la(l),n=0;n<l;++n)e[n]&&(A[n]=Ap[u[e[n]-1]++]>>>15-e[n]);return A}),Rn=new at(288);for(Ee=0;Ee<144;++Ee)Rn[Ee]=8;var Ee;for(Ee=144;Ee<256;++Ee)Rn[Ee]=9;var Ee;for(Ee=256;Ee<280;++Ee)Rn[Ee]=7;var Ee;for(Ee=280;Ee<288;++Ee)Rn[Ee]=8;var Ee,SA=new at(32);for(Ee=0;Ee<32;++Ee)SA[Ee]=5;var Ee,zS=ul(Rn,9,0),CS=ul(Rn,9,1),ES=ul(SA,5,0),RS=ul(SA,5,1),ap=function(e){for(var t=e[0],a=1;a<e.length;++a)e[a]>t&&(t=e[a]);return t},Da=function(e,t,a){var l=t/8|0;return(e[l]|e[l+1]<<8)>>(t&7)&a},lp=function(e,t){var a=t/8|0;return(e[a]|e[a+1]<<8|e[a+2]<<16)>>(t&7)},cp=function(e){return(e+7)/8|0},LA=function(e,t,a){(t==null||t<0)&&(t=0),(a==null||a>e.length)&&(a=e.length);var l=new(e.BYTES_PER_ELEMENT==2?la:e.BYTES_PER_ELEMENT==4?zi:at)(a-t);return l.set(e.subarray(t,a)),l};var PS=["unexpected EOF","invalid block type","invalid length/literal","invalid distance","stream finished","no stream handler",,"no callback","invalid UTF-8 data","extra field too long","date not in range 1980-2099","filename too long","stream finishing","invalid zip data"],aa=function(e,t,a){var l=new Error(t||PS[e]);if(l.code=e,Error.captureStackTrace&&Error.captureStackTrace(l,aa),!a)throw l;return l},HS=function(e,t,a){var l=e.length;if(!l||a&&a.f&&!a.l)return t||new at(0);var n=!t||a,r=!a||a.i;a||(a={}),t||(t=new at(l*3));var u=function(Xe){var B=t.length;if(Xe>B){var Le=new at(Math.max(B*2,Xe));Le.set(t),t=Le}},A=a.f||0,o=a.p||0,d=a.b||0,f=a.l,p=a.d,c=a.m,m=a.n,x=l*8;do{if(!f){A=Da(e,o,1);var y=Da(e,o+1,3);if(o+=3,y)if(y==1)f=CS,p=RS,c=9,m=5;else if(y==2){var S=Da(e,o,31)+257,w=Da(e,o+10,15)+4,k=S+Da(e,o+5,31)+1;o+=14;for(var E=new at(k),b=new at(19),I=0;I<w;++I)b[up[I]]=Da(e,o+I*3,7);o+=w*3;for(var O=ap(b),g=(1<<O)-1,R=ul(b,O,1),I=0;I<k;){var N=R[Da(e,o,g)];o+=N&15;var L=N>>>4;if(L<16)E[I++]=L;else{var se=0,_=0;for(L==16?(_=3+Da(e,o,3),o+=2,se=E[I-1]):L==17?(_=3+Da(e,o,7),o+=3):L==18&&(_=11+Da(e,o,127),o+=7);_--;)E[I++]=se}}var fe=E.subarray(0,S),Re=E.subarray(S);c=ap(fe),m=ap(Re),f=ul(fe,c,1),p=ul(Re,m,1)}else aa(1);else{var L=cp(o)+4,v=e[L-4]|e[L-3]<<8,h=L+v;if(h>l){r&&aa(0);break}n&&u(d+v),t.set(e.subarray(L,h),d),a.b=d+=v,a.p=o=h*8,a.f=A;continue}if(o>x){r&&aa(0);break}}n&&u(d+131072);for(var D=(1<<c)-1,J=(1<<m)-1,re=o;;re=o){var se=f[lp(e,o)&D],Y=se>>>4;if(o+=se&15,o>x){r&&aa(0);break}if(se||aa(2),Y<256)t[d++]=Y;else if(Y==256){re=o,f=null;break}else{var F=Y-254;if(Y>264){var I=Y-257,Z=Ci[I];F=Da(e,o,(1<<Z)-1)+w2[I],o+=Z}var Be=p[lp(e,o)&J],ce=Be>>>4;Be||aa(3),o+=Be&15;var Re=kS[ce];if(ce>3){var Z=Ei[ce];Re+=lp(e,o)&(1<<Z)-1,o+=Z}if(o>x){r&&aa(0);break}n&&u(d+131072);for(var ne=d+F;d<ne;d+=4)t[d]=t[d-Re],t[d+1]=t[d+1-Re],t[d+2]=t[d+2-Re],t[d+3]=t[d+3-Re];d=ne}}a.l=f,a.p=re,a.b=d,a.f=A,f&&(A=1,a.m=c,a.d=p,a.n=m)}while(!A);return d==t.length?t:LA(t,0,d)},Bl=function(e,t,a){a<<=t&7;var l=t/8|0;e[l]|=a,e[l+1]|=a>>>8},xA=function(e,t,a){a<<=t&7;var l=t/8|0;e[l]|=a,e[l+1]|=a>>>8,e[l+2]|=a>>>16},np=function(e,t){for(var a=[],l=0;l<e.length;++l)e[l]&&a.push({s:l,f:e[l]});var n=a.length,r=a.slice();if(!n)return[pp,0];if(n==1){var u=new at(a[0].s+1);return u[a[0].s]=1,[u,1]}a.sort(function(k,E){return k.f-E.f}),a.push({s:-1,f:25001});var A=a[0],o=a[1],d=0,f=1,p=2;for(a[0]={s:-1,f:A.f+o.f,l:A,r:o};f!=n-1;)A=a[a[d].f<a[p].f?d++:p++],o=a[d!=f&&a[d].f<a[p].f?d++:p++],a[f++]={s:-1,f:A.f+o.f,l:A,r:o};for(var c=r[0].s,l=1;l<n;++l)r[l].s>c&&(c=r[l].s);var m=new la(c+1),x=op(a[f-1],m,0);if(x>t){var l=0,y=0,L=x-t,v=1<<L;for(r.sort(function(E,b){return m[b.s]-m[E.s]||E.f-b.f});l<n;++l){var h=r[l].s;if(m[h]>t)y+=v-(1<<x-m[h]),m[h]=t;else break}for(y>>>=L;y>0;){var S=r[l].s;m[S]<t?y-=1<<t-m[S]++-1:++l}for(;l>=0&&y;--l){var w=r[l].s;m[w]==t&&(--m[w],++y)}x=t}return[new at(m),x]},op=function(e,t,a){return e.s==-1?Math.max(op(e.l,t,a+1),op(e.r,t,a+1)):t[e.s]=a},h2=function(e){for(var t=e.length;t&&!e[--t];);for(var a=new la(++t),l=0,n=e[0],r=1,u=function(o){a[l++]=o},A=1;A<=t;++A)if(e[A]==n&&A!=t)++r;else{if(!n&&r>2){for(;r>138;r-=138)u(32754);r>2&&(u(r>10?r-11<<5|28690:r-3<<5|12305),r=0)}else if(r>3){for(u(n),--r;r>6;r-=6)u(8304);r>2&&(u(r-3<<5|8208),r=0)}for(;r--;)u(n);r=1,n=e[A]}return[a.subarray(0,l),t]},yA=function(e,t){for(var a=0,l=0;l<t.length;++l)a+=e[l]*t[l];return a},ip=function(e,t,a){var l=a.length,n=cp(t+2);e[n]=l&255,e[n+1]=l>>>8,e[n+2]=e[n]^255,e[n+3]=e[n+1]^255;for(var r=0;r<l;++r)e[n+r+4]=a[r];return(n+4+l)*8},x2=function(e,t,a,l,n,r,u,A,o,d,f){Bl(t,f++,a),++n[256];for(var p=np(n,15),c=p[0],m=p[1],x=np(r,15),y=x[0],L=x[1],v=h2(c),h=v[0],S=v[1],w=h2(y),k=w[0],E=w[1],b=new la(19),I=0;I<h.length;++I)b[h[I]&31]++;for(var I=0;I<k.length;++I)b[k[I]&31]++;for(var O=np(b,7),g=O[0],R=O[1],N=19;N>4&&!g[up[N-1]];--N);var se=d+5<<3,_=yA(n,Rn)+yA(r,SA)+u,fe=yA(n,c)+yA(r,y)+u+14+3*N+yA(b,g)+(2*b[16]+3*b[17]+7*b[18]);if(se<=_&&se<=fe)return ip(t,f,e.subarray(o,o+d));var Re,D,J,re;if(Bl(t,f,1+(fe<_)),f+=2,fe<_){Re=ul(c,m,0),D=c,J=ul(y,L,0),re=y;var Y=ul(g,R,0);Bl(t,f,S-257),Bl(t,f+5,E-1),Bl(t,f+10,N-4),f+=14;for(var I=0;I<N;++I)Bl(t,f+3*I,g[up[I]]);f+=3*N;for(var F=[h,k],Z=0;Z<2;++Z)for(var Be=F[Z],I=0;I<Be.length;++I){var ce=Be[I]&31;Bl(t,f,Y[ce]),f+=g[ce],ce>15&&(Bl(t,f,Be[I]>>>5&127),f+=Be[I]>>>12)}}else Re=zS,D=Rn,J=ES,re=SA;for(var I=0;I<A;++I)if(l[I]>255){var ce=l[I]>>>18&31;xA(t,f,Re[ce+257]),f+=D[ce+257],ce>7&&(Bl(t,f,l[I]>>>23&31),f+=Ci[ce]);var ne=l[I]&31;xA(t,f,J[ne]),f+=re[ne],ne>3&&(xA(t,f,l[I]>>>5&8191),f+=Ei[ne])}else xA(t,f,Re[l[I]]),f+=D[l[I]];return xA(t,f,Re[256]),f+D[256]},XS=new zi([65540,131080,131088,131104,262176,1048704,1048832,2114560,2117632]),pp=new at(0),MS=function(e,t,a,l,n,r){var u=e.length,A=new at(l+u+5*(1+Math.ceil(u/7e3))+n),o=A.subarray(l,A.length-n),d=0;if(!t||u<8)for(var f=0;f<=u;f+=65535){var p=f+65535;p>=u&&(o[d>>3]=r),d=ip(o,d+1,e.subarray(f,p))}else{for(var c=XS[t-1],m=c>>>13,x=c&8191,y=(1<<a)-1,L=new la(32768),v=new la(y+1),h=Math.ceil(a/3),S=2*h,w=function(z){return(e[z]^e[z+1]<<h^e[z+2]<<S)&y},k=new zi(25e3),E=new la(288),b=new la(32),I=0,O=0,f=0,g=0,R=0,N=0;f<u;++f){var se=w(f),_=f&32767,fe=v[se];if(L[_]=fe,v[se]=_,R<=f){var Re=u-f;if((I>7e3||g>24576)&&Re>423){d=x2(e,o,0,k,E,b,O,g,N,f-N,d),g=I=O=0,N=f;for(var D=0;D<286;++D)E[D]=0;for(var D=0;D<30;++D)b[D]=0}var J=2,re=0,Y=x,F=_-fe&32767;if(Re>2&&se==w(f-F))for(var Z=Math.min(m,Re)-1,Be=Math.min(32767,f),ce=Math.min(258,Re);F<=Be&&--Y&&_!=fe;){if(e[f+J]==e[f+J-F]){for(var ne=0;ne<ce&&e[f+ne]==e[f+ne-F];++ne);if(ne>J){if(J=ne,re=F,ne>Z)break;for(var Xe=Math.min(F,ne-2),B=0,D=0;D<Xe;++D){var Le=f-F+D+32768&32767,ra=L[Le],Vt=Le-ra+32768&32767;Vt>B&&(B=Vt,fe=Le)}}}_=fe,fe=L[_],F+=_-fe+32768&32767}if(re){k[g++]=268435456|sp[J]<<18|v2[re];var Nt=sp[J]&31,Dt=v2[re]&31;O+=Ci[Nt]+Ei[Dt],++E[257+Nt],++b[Dt],R=f+J,++I}else k[g++]=e[f],++E[e[f]]}}d=x2(e,o,r,k,E,b,O,g,N,f-N,d),!r&&d&7&&(d=ip(o,d+1,pp))}return LA(A,0,l+cp(d)+n)},qS=(function(){for(var e=new Int32Array(256),t=0;t<256;++t){for(var a=t,l=9;--l;)a=(a&1&&-306674912)^a>>>1;e[t]=a}return e})(),TS=function(){var e=-1;return{p:function(t){for(var a=e,l=0;l<t.length;++l)a=qS[a&255^t[l]]^a>>>8;e=a},d:function(){return~e}}};var VS=function(e,t,a,l,n){return MS(e,t.level==null?6:t.level,t.mem==null?Math.ceil(Math.max(8,Math.min(13,Math.log(e.length)))*1.5):12+t.mem,a,l,!n)},b2=function(e,t){var a={};for(var l in e)a[l]=e[l];for(var l in t)a[l]=t[l];return a};var rl=function(e,t){return e[t]|e[t+1]<<8},ja=function(e,t){return(e[t]|e[t+1]<<8|e[t+2]<<16|e[t+3]<<24)>>>0},rp=function(e,t){return ja(e,t)+ja(e,t+4)*4294967296},Ht=function(e,t,a){for(;a;++t)e[t]=a,a>>>=8};function DS(e,t){return VS(e,t||{},0,0)}function jS(e,t){return HS(e,t)}var O2=function(e,t,a,l){for(var n in e){var r=e[n],u=t+n,A=l;Array.isArray(r)&&(A=b2(l,r[1]),r=r[0]),r instanceof at?a[u]=[r,A]:(a[u+="/"]=[new at(0),A],O2(r,u,a,l))}},y2=typeof TextEncoder<"u"&&new TextEncoder,dp=typeof TextDecoder<"u"&&new TextDecoder,US=0;try{dp.decode(pp,{stream:!0}),US=1}catch{}var GS=function(e){for(var t="",a=0;;){var l=e[a++],n=(l>127)+(l>223)+(l>239);if(a+n>e.length)return[t,LA(e,a-1)];n?n==3?(l=((l&15)<<18|(e[a++]&63)<<12|(e[a++]&63)<<6|e[a++]&63)-65536,t+=String.fromCharCode(55296|l>>10,56320|l&1023)):n&1?t+=String.fromCharCode((l&31)<<6|e[a++]&63):t+=String.fromCharCode((l&15)<<12|(e[a++]&63)<<6|e[a++]&63):t+=String.fromCharCode(l)}};function gA(e,t){if(t){for(var a=new at(e.length),l=0;l<e.length;++l)a[l]=e.charCodeAt(l);return a}if(y2)return y2.encode(e);for(var n=e.length,r=new at(e.length+(e.length>>1)),u=0,A=function(f){r[u++]=f},l=0;l<n;++l){if(u+5>r.length){var o=new at(u+8+(n-l<<1));o.set(r),r=o}var d=e.charCodeAt(l);d<128||t?A(d):d<2048?(A(192|d>>6),A(128|d&63)):d>55295&&d<57344?(d=65536+(d&1047552)|e.charCodeAt(++l)&1023,A(240|d>>18),A(128|d>>12&63),A(128|d>>6&63),A(128|d&63)):(A(224|d>>12),A(128|d>>6&63),A(128|d&63))}return LA(r,0,u)}function Pu(e,t){if(t){for(var a="",l=0;l<e.length;l+=16384)a+=String.fromCharCode.apply(null,e.subarray(l,l+16384));return a}else{if(dp)return dp.decode(e);var n=GS(e),r=n[0],u=n[1];return u.length&&aa(8),r}}var BS=function(e,t){return t+30+rl(e,t+26)+rl(e,t+28)},NS=function(e,t,a){var l=rl(e,t+28),n=Pu(e.subarray(t+46,t+46+l),!(rl(e,t+8)&2048)),r=t+46+l,u=ja(e,t+20),A=a&&u==4294967295?WS(e,r):[u,ja(e,t+24),ja(e,t+42)],o=A[0],d=A[1],f=A[2];return[rl(e,t+10),o,d,n,r+rl(e,t+30)+rl(e,t+32),f]},WS=function(e,t){for(;rl(e,t)!=1;t+=4+rl(e,t+2));return[rp(e,t+12),rp(e,t+4),rp(e,t+20)]},fp=function(e){var t=0;if(e)for(var a in e){var l=e[a].length;l>65535&&aa(9),t+=l+4}return t},S2=function(e,t,a,l,n,r,u,A){var o=l.length,d=a.extra,f=A&&A.length,p=fp(d);Ht(e,t,u!=null?33639248:67324752),t+=4,u!=null&&(e[t++]=20,e[t++]=a.os),e[t]=20,t+=2,e[t++]=a.flag<<1|(r<0&&8),e[t++]=n&&8,e[t++]=a.compression&255,e[t++]=a.compression>>8;var c=new Date(a.mtime==null?Date.now():a.mtime),m=c.getFullYear()-1980;if((m<0||m>119)&&aa(10),Ht(e,t,m<<25|c.getMonth()+1<<21|c.getDate()<<16|c.getHours()<<11|c.getMinutes()<<5|c.getSeconds()>>>1),t+=4,r!=-1&&(Ht(e,t,a.crc),Ht(e,t+4,r<0?-r-2:r),Ht(e,t+8,a.size)),Ht(e,t+12,o),Ht(e,t+14,p),t+=16,u!=null&&(Ht(e,t,f),Ht(e,t+6,a.attrs),Ht(e,t+10,u),t+=14),e.set(l,t),t+=o,p)for(var x in d){var y=d[x],L=y.length;Ht(e,t,+x),Ht(e,t+2,L),e.set(y,t+4),t+=4+L}return f&&(e.set(A,t),t+=f),t},JS=function(e,t,a,l,n){Ht(e,t,101010256),Ht(e,t+8,a),Ht(e,t+10,a),Ht(e,t+12,l),Ht(e,t+16,n)};function k2(e,t){t||(t={});var a={},l=[];O2(e,"",a,t);var n=0,r=0;for(var u in a){var A=a[u],o=A[0],d=A[1],f=d.level==0?0:8,p=gA(u),c=p.length,m=d.comment,x=m&&gA(m),y=x&&x.length,L=fp(d.extra);c>65535&&aa(11);var v=f?DS(o,d):o,h=v.length,S=TS();S.p(o),l.push(b2(d,{size:o.length,crc:S.d(),c:v,f:p,m:x,u:c!=u.length||x&&m.length!=y,o:n,compression:f})),n+=30+c+L+h,r+=76+2*(c+L)+(y||0)+h}for(var w=new at(r+22),k=n,E=r-n,b=0;b<l.length;++b){var p=l[b];S2(w,p.o,p,p.f,p.u,p.c.length);var I=30+p.f.length+fp(p.extra);w.set(p.c,p.o+I),S2(w,n,p,p.f,p.u,p.c.length,p.o,p.m),n+=16+I+(p.m?p.m.length:0)}return JS(w,n,l.length,E,k),w}function z2(e,t){for(var a={},l=e.length-22;ja(e,l)!=101010256;--l)(!l||e.length-l>65558)&&aa(13);var n=rl(e,l+8);if(!n)return{};var r=ja(e,l+16),u=r==4294967295||n==65535;if(u){var A=ja(e,l-12);u=ja(e,A)==101075792,u&&(n=ja(e,A+32),r=ja(e,A+48))}for(var o=t&&t.filter,d=0;d<n;++d){var f=NS(e,r,u),p=f[0],c=f[1],m=f[2],x=f[3],y=f[4],L=f[5],v=BS(e,L);r=y,(!o||o({name:x,size:c,originalSize:m,compression:p}))&&(p?p==8?a[x]=jS(e.subarray(v,v+c),new at(m)):aa(14,"unknown compression type "+p):a[x]=LA(e,v,v+c))}return a}


var t2=React;
var xi=React;
var vi=(...e)=>e.filter((t,a,l)=>!!t&&t.trim()!==""&&l.indexOf(t)===a).join(" ").trim();
var Ux=e=>e.replace(/([a-z0-9])([A-Z])/g,"$1-$2").toLowerCase();
var Gx=e=>e.replace(/^([A-Z])|[\s-_]+(\w)/g,(t,a,l)=>l?l.toUpperCase():a.toLowerCase());
var Gc=e=>{let t=Gx(e);return t.charAt(0).toUpperCase()+t.slice(1)};
var Ys=React;
var hi={xmlns:"http://www.w3.org/2000/svg",width:24,height:24,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:2,strokeLinecap:"round",strokeLinejoin:"round"};
var Bx=e=>{for(let t in e)if(t.startsWith("aria-")||t==="role"||t==="title")return!0;return!1};
var xu=React;
var I9=(0,xu.createContext)({});
var Nx=()=>(0,xu.useContext)(I9);
var Wx=(0,Ys.forwardRef)(({color:e,size:t,strokeWidth:a,absoluteStrokeWidth:l,className:n="",children:r,iconNode:u,...A},o)=>{let{size:d=24,strokeWidth:f=2,absoluteStrokeWidth:p=!1,color:c="currentColor",className:m=""}=Nx()??{},x=l??p?Number(a??f)*24/Number(t??d):a??f;return(0,Ys.createElement)("svg",{ref:o,...hi,width:t??d??hi.width,height:t??d??hi.height,stroke:e??c,strokeWidth:x,className:vi("lucide",m,n),...!r&&!Bx(A)&&{"aria-hidden":"true"},...A},[...u.map(([y,L])=>(0,Ys.createElement)(y,L)),...Array.isArray(r)?r:[r]])});
var U=(e,t)=>{let a=(0,xi.forwardRef)(({className:l,...n},r)=>(0,xi.createElement)(Wx,{ref:r,iconNode:t,className:vi(`lucide-${Ux(Gc(e))}`,`lucide-${e}`,l),...n}));return a.displayName=Gc(e),a};
var b9=[["path",{d:"m12 19-7-7 7-7",key:"1l729n"}],["path",{d:"M19 12H5",key:"x3x0zl"}]];
var sr=U("arrow-left",b9);
var P9=[["path",{d:"M12 16v5",key:"zza2cw"}],["path",{d:"M16 14.639V21",key:"1s85h0"}],["path",{d:"M20 10.656V21",key:"q45596"}],["path",{d:"m22 3-8.646 8.646a.5.5 0 0 1-.708 0L9.354 8.354a.5.5 0 0 0-.707 0L2 15",key:"1fw8x9"}],["path",{d:"M4 18.463V21",key:"1otddq"}],["path",{d:"M8 14.656V21",key:"1t2idw"}]];
var Ar=U("chart-no-axes-combined",P9);
var U9=[["path",{d:"M12 15V3",key:"m9g1x1"}],["path",{d:"M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4",key:"ih7n3h"}],["path",{d:"m7 10 5 5 5-5",key:"brsn70"}]];
var Ra=U("download",U9);
var $9=[["path",{d:"M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8",key:"v9h5vc"}],["path",{d:"M21 3v5h-5",key:"1q7to0"}],["path",{d:"M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16",key:"3uifl3"}],["path",{d:"M8 16H3v5",key:"1cv678"}]];
var Dl=U("refresh-cw",$9);
var eS=[["path",{d:"M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8",key:"1357e3"}],["path",{d:"M3 3v5h5",key:"1xhq8a"}],["path",{d:"M12 7v5l4 2",key:"1fdv2h"}]];
var el=U("rotate-ccw-clock",eS);
var nS=[["path",{d:"M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.123 2.123 0 0 0 1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.123 2.123 0 0 0-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.122 2.122 0 0 0-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.122 2.122 0 0 0-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.122 2.122 0 0 0 1.597-1.16z",key:"r04s7s"}]];
var sA=U("star",nS);
var al = ["1", "2", "3"];
function ea(e) {
  return !!e?.includes("完成") && !/(?:未|待)完成/.test(e);
};
function Wc() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit"
  }).format(new Date());
};
function iA(e) {
  let a = String(e ?? "").normalize("NFKC").trim().match(/^(\d{4})[-/.年]\s*(\d{1,2})[-/.月]\s*(\d{1,2})日?$/);
  if (!a) return "";
  let [, l, n, r] = a,
    u = l + "-" + n.padStart(2, "0") + "-" + r.padStart(2, "0"),
    A = Date.parse(u + "T00:00:00Z");
  return Number.isFinite(A) && new Date(A).toISOString().slice(0, 10) === u ? u : "";
};
function dA(...e) {
  return e.map(iA).find(Boolean) || "";
};
function Cn(e, t) {
  let a = e.filter(A => ea(A.status) || !!A.actual && A.actual <= t),
    l = new Set(a.map(A => A.id)),
    n = e.filter(A => !l.has(A.id)),
    r = n.filter(A => A.due && A.due < t || /延期|滞后/.test(A.status)).sort((A, o) => (A.due || "9999").localeCompare(o.due || "9999")),
    u = n.filter(A => A.bottleneck || /受阻|暂停|卡点|瓶颈/.test(A.status));
  return {
    total: e.length,
    done: a.length,
    late: r,
    blocked: u,
    missingDates: n.filter(A => !A.due).length
  };
};
function Fc(e) {
  return e && /受阻|卡点|瓶颈|暂停|停滞|未解决|不具备/.test(e) && !/^\s*(?:无|暂无|已解决|已解除)/.test(e) ? e : "";
};
var de = runtime;
var e2 = (e, t) => t ? (e * 100 / t).toFixed(1) + "%" : "—";
function vS(e, t) {
  return e.map(a => {
    let l = Cn(a.rows, t),
      n = new Set(l.late.map(u => u.id)),
      r = a.rows.filter(u => u.due || n.has(u.id)).length;
    return {
      ...a,
      ...l,
      assessable: r
    };
  });
};
function hS(e, t) {
  let a = e.flatMap(p => p.late).sort((p, c) => (p.due || "9999").localeCompare(c.due || "9999")),
    l = e.flatMap(p => p.blocked),
    n = e.reduce((p, c) => p + c.missingDates, 0),
    r = e.reduce((p, c) => p + c.total, 0),
    u = p => p.slice(0, 3).map(c => c.name.replace(/\s+/g, " ").trim()).map(c => c.length > 38 ? c.slice(0, 38) + "…" : c).join("、"),
    A = a.filter(p => p.due && Date.parse(t) - Date.parse(p.due) >= 60 * 864e5),
    o = new Map();
  for (let p of a) for (let c of new Set((p.owner || "").split(/[、，]/).map(m => m.trim()).filter(Boolean))) o.set(c, (o.get(c) || 0) + 1);
  let d = [...o].sort((p, c) => c[1] - p[1]).filter(([, p]) => p >= 2).slice(0, 3),
    f = [];
  return A.length ? f.push({
    label: "升级督办",
    text: "有 " + A.length + " 项已滞后至少 60 天（" + u(A) + "）。请责任团队给出卡点、所需支持和可承诺的新完成日，提交例会协调。"
  }) : a.length && f.push({
    label: "滞后纠偏",
    text: "优先跟进 " + u(a) + "，复核剩余工作和依赖方，确定下一节点及复核时间。"
  }), l.length && f.push({
    label: "受阻处理",
    text: "当前有 " + l.length + " 项受阻（" + u(l) + "）。逐项明确需协调的决策、协同人和解阻期限。"
  }), d.length && f.push({
    label: "协调资源",
    text: "滞后集中在 " + d.map(([p, c]) => p + "（" + c + " 项）").join("、") + "，建议集中核对工作量与依赖，优先保障关键节点。"
  }), n && f.push({
    label: "补齐计划",
    text: n + " 项未完成工作缺少有效日期。请补充预计完成日，纳入后续预警。"
  }), r && !f.length && f.push({
    label: "跟进建议",
    text: "按当前数据未发现滞后、受阻或未填日期的未完成项。继续跟进下一批到期节点，完成后及时更新结果。"
  }), f;
};
function cr({
  scope: e,
  asOf: t,
  groups: a = [],
  notes: l = [],
  facts: n = []
}) {
  let [r, u] = (0, t2.useState)(""),
    A = vS(a, t),
    o = [...hS(A, t), ...l];
  return (0, de.jsxs)("section", {
    className: "panel moduleAnalysis",
    "aria-label": "AI 分析",
    children: [(0, de.jsxs)("div", {
      className: "panelhead",
      children: [(0, de.jsxs)("div", {
        children: [(0, de.jsxs)("h2", {
          children: [(0, de.jsx)(Ar, {
            size: 16,
            "aria-hidden": "true"
          }), " AI 分析 ", (0, de.jsx)("span", {
            className: "badge gray",
            children: "本地规则"
          })]
        }), (0, de.jsxs)("small", {
          children: [e, " · 截至 ", t]
        })]
      }), (0, de.jsxs)("button", {
        className: "btn small",
        type: "button",
        onClick: () => u(new Date().toLocaleTimeString("zh-CN", {
          timeZone: "Asia/Shanghai",
          hour12: !1
        })),
        children: [(0, de.jsx)(Dl, {
          size: 14
        }), "重新分析"]
      })]
    }), (0, de.jsxs)("div", {
      className: "moduleAnalysisBody",
      children: [n.length > 0 && (0, de.jsx)("div", {
        className: "analysisFacts",
        children: n.map(d => (0, de.jsxs)("span", {
          children: [d.label, " ", (0, de.jsx)("strong", {
            children: d.value
          })]
        }, d.label))
      }), A.length > 0 && (0, de.jsx)("div", {
        className: "analysisTable",
        children: (0, de.jsxs)("table", {
          className: "dataTable",
          children: [(0, de.jsx)("thead", {
            children: (0, de.jsxs)("tr", {
              children: [(0, de.jsx)("th", {
                children: "分析范围"
              }), (0, de.jsx)("th", {
                children: "总数"
              }), (0, de.jsx)("th", {
                children: "完成率"
              }), (0, de.jsx)("th", {
                children: "当前滞后率"
              }), (0, de.jsx)("th", {
                children: "受阻"
              }), (0, de.jsx)("th", {
                children: "未完成待补日期"
              })]
            })
          }), (0, de.jsx)("tbody", {
            children: A.map(d => (0, de.jsxs)("tr", {
              children: [(0, de.jsx)("th", {
                scope: "row",
                children: d.label
              }), (0, de.jsx)("td", {
                children: d.total
              }), (0, de.jsxs)("td", {
                children: [e2(d.done, d.total), " ", (0, de.jsxs)("small", {
                  children: ["（", d.done, "/", d.total, "）"]
                })]
              }), (0, de.jsxs)("td", {
                className: d.late.length ? "analysisLate" : void 0,
                children: [e2(d.late.length, d.assessable), " ", (0, de.jsxs)("small", {
                  children: ["（", d.late.length, "/", d.assessable, "）"]
                })]
              }), (0, de.jsx)("td", {
                children: d.blocked.length
              }), (0, de.jsx)("td", {
                children: d.missingDates
              })]
            }, d.label))
          })]
        })
      }), o.length > 0 && (0, de.jsx)("ul", {
        children: o.map(({
          label: d,
          text: f
        }) => (0, de.jsxs)("li", {
          children: [(0, de.jsxs)("strong", {
            children: [d, "　"]
          }), f]
        }, d))
      }), A.length > 0 && (0, de.jsx)("p", {
        className: "muted",
        children: "完成率 = 已完成 ÷ 总数。当前滞后率 = 未完成且已逾期或明确标记滞后 ÷ 可判定项（有有效日期或滞后标记）。"
      }), r && (0, de.jsxs)("p", {
        className: "muted",
        role: "status",
        children: ["已于 ", r, " 重新分析。"]
      })]
    })]
  });
};
var ft = React;
var fA = {
  red: {
    label: "红色",
    fill: "#b32424"
  },
  orange: {
    label: "橙色",
    fill: "#914613"
  },
  green: {
    label: "绿色",
    fill: "#196644"
  },
  blue: {
    label: "蓝色",
    fill: "#225796"
  }
};
function Zc(e, t) {
  let a = Array.from({
    length: e
  }, () => ({}));
  for (let {
    start: l,
    end: n,
    bold: r,
    color: u
  } of t) if (!(!Number.isInteger(l) || !Number.isInteger(n) || l < 0 || n > e || l >= n)) for (let A = l; A < n; A++) r === !0 && (a[A].bold = !0), u && Object.hasOwn(fA, u) && (a[A].color = u);
  return a;
};
function Yc(e) {
  let t = [];
  for (let [a, l] of e.entries()) {
    if (!l.bold && !l.color) continue;
    let n = t.at(-1);
    n?.end === a && n.bold === l.bold && n.color === l.color ? n.end++ : t.push({
      start: a,
      end: a + 1,
      ...(l.bold ? {
        bold: !0
      } : {}),
      ...(l.color ? {
        color: l.color
      } : {})
    });
  }
  return t;
};
function zu(e, t) {
  return Yc(Zc(e.length, t));
};
function n2(e, t, a, l, n) {
  if (l <= a) return t;
  let r = Zc(e.length, t),
    u = n === "bold" && r.slice(a, l).every(A => A.bold);
  for (let A = a; A < l; A++) n === "bold" ? r[A].bold = u ? void 0 : !0 : r[A].color = n === "default" ? void 0 : n;
  return Yc(r);
};
function Li(e, t, a) {
  if (!a.length || e === t) return a;
  let l = 0,
    n = e.length,
    r = t.length;
  for (; l < n && l < r && e[l] === t[l];) l++;
  for (; n > l && r > l && e[n - 1] === t[r - 1];) n--, r--;
  let u = Zc(e.length, a),
    A = u[l] || u[l - 1] || {};
  return Yc([...u.slice(0, l), ...Array.from({
    length: r - l
  }, () => A), ...u.slice(n)]);
};
function Cu(e, t, a, l, n) {
  return a.text === l.text ? e : [{
    at: t,
    before: a,
    after: l,
    label: n
  }, ...(e || [])];
};
var pA = ["未启动", "进行中", "按时完成", "延期完成"];
var pr = runtime;
function Tt({
  text: e,
  styles: t
}) {
  let a = 0,
    l = t.map(({
      start: n,
      end: r,
      bold: u,
      color: A
    }) => {
      let o = e.slice(a, n);
      return a = r, (0, pr.jsxs)("span", {
        children: [o, (0, pr.jsx)("span", {
          style: {
            fontWeight: u ? 700 : void 0,
            color: A ? fA[A]?.fill : void 0
          },
          children: e.slice(n, r)
        })]
      }, n);
    });
  return (0, pr.jsxs)(pr.Fragment, {
    children: [l, e.slice(a)]
  });
};
var pe = runtime;
var LS = {
    projectCell: {
      label: "项目进度",
      type: "textarea"
    },
    projectShortCell: {
      label: "项目进度",
      type: "text"
    },
    projectStatus: {
      label: "状态",
      type: "select"
    },
    projectParent: {
      label: "调整层级",
      type: "select"
    },
    priority: {
      label: "重要级别",
      type: "select"
    },
    content: {
      label: "事项",
      type: "textarea"
    },
    informationSource: {
      label: "来源说明",
      type: "text"
    },
    department: {
      label: "责任部门",
      type: "textarea"
    },
    owners: {
      label: "责任人",
      type: "textarea"
    },
    forecast: {
      label: "预计完成",
      type: "date"
    },
    goalDate: {
      label: "日期",
      type: "date"
    },
    state: {
      label: "状态",
      type: "select"
    },
    progress: {
      label: "进度",
      type: "number"
    },
    update: {
      label: "最新反馈",
      type: "textarea"
    },
    assessment: {
      label: "是否纳入绩效考核",
      type: "select"
    }
  };
var A2 = (0, ft.createContext)(null);
function Ul({
  children: e
}) {
  let [t, a] = (0, ft.useState)(null);
  return (0, pe.jsx)(A2.Provider, {
    value: {
      active: t,
      setActive: a
    },
    children: e
  });
};
function wS(e, t) {
  return t === "owners" ? e.owners.join("、") : t === "state" ? e.state || "待反馈" : String(e[t] ?? "");
};
function $c(e, t) {
  return e === "owners" ? [...new Set(t.split(/[、,，;；\n]+/).map(a => a.trim()).filter(Boolean))] : e === "progress" ? t === "" ? null : Number(t) : t;
};
function ut({
  record: e,
  field: t,
  allowed: a,
  save: l,
  children: n,
  fieldLabel: r,
  affectedRows: u,
  formatting: A,
  selectOptions: d
}) {
  a = React.useContext(Access) && a;
  let f = (0, ft.useId)(),
    p = (0, ft.useContext)(A2),
    [c, m] = (0, ft.useState)(""),
    [x, y] = (0, ft.useState)([]),
    [L, v] = (0, ft.useState)({
      value: "",
      version: 0,
      styles: []
    }),
    h = (0, ft.useRef)(null),
    S = (0, ft.useRef)(null),
    w = (0, ft.useRef)(null),
    k = (0, ft.useRef)(!1),
    [E, b] = (0, ft.useState)(""),
    [I, O] = (0, ft.useState)(!1),
    {
      label: g,
      type: R
    } = LS[t],
    N = r || g,
    se = p?.active === f;
  (0, ft.useLayoutEffect)(() => {
    if (!a) return;
    if (!se) {
      if (k.current) {
        w.current?.focus({
          preventScroll: true
        });
        k.current = false;
      }
      return;
    }
    const form = S.current;
    if (!form) return;
    const area = form.closest(".tablewrap");
    function alignEditor() {
      form.style.setProperty("--edit-shift", "0px");
      if (!area) return;
      const box = form.getBoundingClientRect(),
        limits = area.getBoundingClientRect();
      const limit = Math.min(limits.left + area.clientWidth, window.innerWidth) - 12;
      const left = Math.max(limits.left, 0) + 12;
      const shift = Math.min(0, limit - box.right);
      form.style.setProperty("--edit-shift", Math.min(0, Math.max(left - box.left, shift)) + "px");
    }
    alignEditor();
    form.querySelector("textarea,input,select")?.focus({
      preventScroll: true
    });
    if (area && form.getBoundingClientRect().bottom > area.getBoundingClientRect().bottom - 12) form.scrollIntoView({
      block: "nearest",
      inline: "nearest"
    });
    alignEditor();
    k.current = true;
    window.addEventListener("resize", alignEditor);
    area?.addEventListener("scroll", alignEditor, {
      passive: true
    });
    return () => {
      window.removeEventListener("resize", alignEditor);
      area?.removeEventListener("scroll", alignEditor);
    };
  }, [se, a]);
  if (!a) return (0, pe.jsx)(pe.Fragment, {
    children: n
  });
  if (!se) return (0, pe.jsx)("button", {
    type: "button",
    ref: w,
    className: "inlineTaskValue",
    title: "点击编辑" + N,
    "aria-disabled": p.active !== null,
    onClick: B => {
      if (B.stopPropagation(), p.active !== null) return;
      let Le = wS(e, t);
      v({
        value: Le,
        version: e.version || 0,
        styles: A || [],
        cellWidth: B.currentTarget.closest("td,dd")?.clientWidth || B.currentTarget.clientWidth || 0
      }), m(Le), y(A || []), b(""), p.setActive(f);
    },
    children: n
  });
  let _ = JSON.stringify($c(t, c)) !== JSON.stringify($c(t, L.value)) || A !== void 0 && JSON.stringify(x) !== JSON.stringify(L.styles);
  function fe(B) {
    A !== void 0 && y(Li(c, B, x)), m(B);
  }
  function Re(B) {
    let Le = h.current;
    if (!Le || !c) return;
    let ra = Le.selectionStart ?? 0,
      Vt = Le.selectionEnd ?? 0,
      Nt = Vt > ra ? ra : 0,
      Dt = Vt > ra ? Vt : c.length;
    y(n2(c, x, Nt, Dt, B)), Le.focus(), Le.setSelectionRange(Nt, Dt);
  }
  async function D() {
    if (!I) {
      if (!_) {
        p.setActive(null);
        return;
      }
      O(!0), b("");
      try {
        await l(e.id, L.version, {
          [t]: $c(t, c)
        }, A !== void 0 ? x : void 0), p.setActive(null);
      } catch (B) {
        b(B instanceof Error ? B.message : "保存失败，请重试");
      } finally {
        O(!1);
      }
    }
  }
  let J = t === "priority" ? ["", ...al] : t === "projectStatus" ? pA : t === "state" ? ["待反馈", "进行中", "受阻", "已完成", ...(e.kind === "日常事项" ? ["已关闭"] : [])] : ["", "是", "否"],
    re = {
      value: c,
      disabled: I,
      "aria-label": N
    },
    Y = R === "textarea",
    F = t === "owners" || t === "department" || /负责[人部门]|责任[人部门]|牵头科室/.test(N),
    cellWidth = L.cellWidth || 0,
    preferred = Y ? F ? Math.min(400, Math.max(265, 220 + L.value.length * 5)) : Math.min(560, Math.max(380, 318 + L.value.length * 2)) : Math.min(185, Math.max(92, cellWidth + 18)),
    Z = Y ? Math.min(650, Math.max(preferred, cellWidth + 36)) : preferred,
    Be = Math.max(10, Math.floor((Z - 48) / 15)),
    ce = Math.min(11, Math.max(F ? 2 : 3, c.split("\n").reduce((B, Le) => B + Math.max(1, Math.ceil(Le.length / Be)), 0) + 1)),
    ne = {
      "--editor-width": Z + "px"
    },
    Xe = (0, pe.jsxs)("form", {
      ref: S,
      "data-field": t,
      style: ne,
      className: "inlineTaskEditor" + (R === "textarea" ? " inlineTaskLong" : ""),
      onClick: B => B.stopPropagation(),
      onBlur: B => {
        !_ && !I && !B.currentTarget.contains(B.relatedTarget) && p.setActive(null);
      },
      onSubmit: B => {
        B.preventDefault(), D();
      },
      onKeyDown: B => {
        B.nativeEvent.isComposing || B.key === "Escape" && !I && (B.preventDefault(), B.stopPropagation(), p.setActive(null));
      },
      children: [R === "textarea" ? (0, pe.jsx)("textarea", {
        ...re,
        ref: B => {
          h.current = B;
        },
        rows: ce,
        placeholder: t === "owners" ? "多人可用顿号或换行分隔" : void 0,
        required: t === "content",
        onChange: B => fe(B.target.value)
      }) : R === "select" ? (0, pe.jsxs)("select", {
        ...re,
        onChange: B => m(B.target.value),
        children: [t === "projectStatus" && (0, pe.jsx)("option", {
          value: "",
          disabled: !0,
          children: "请选择状态"
        }), d ? d.map(B => (0, pe.jsx)("option", {
          value: B.value,
          children: B.label
        }, B.value)) : J.map(B => (0, pe.jsx)("option", {
          value: B,
          disabled: t === "priority" && !B,
          children: B || "未标记"
        }, B)), !d && c && !J.some(B => B === c) && (0, pe.jsx)("option", {
          value: c,
          disabled: t === "projectStatus",
          children: t === "projectStatus" && c === "已完成" ? "已完成（待确认）" : c
        })]
      }) : (0, pe.jsx)("input", {
        ...re,
        ref: B => {
          h.current = B;
        },
        type: R,
        min: t === "progress" ? 0 : void 0,
        max: t === "progress" ? 100 : void 0,
        step: t === "progress" ? "any" : void 0,
        onChange: B => fe(B.target.value)
      }), A !== void 0 && (0, pe.jsxs)(pe.Fragment, {
        children: [(0, pe.jsxs)("div", {
          className: "inlineTextTools",
          role: "group",
          "aria-label": "文字格式",
          children: [(0, pe.jsx)("button", {
            type: "button",
            className: "btn small",
            disabled: I || !c,
            onMouseDown: B => B.preventDefault(),
            onClick: () => Re("bold"),
            children: (0, pe.jsx)("strong", {
              children: "加粗"
            })
          }), (0, pe.jsxs)("select", {
            "aria-label": "文字颜色",
            value: "",
            disabled: I || !c,
            onChange: B => Re(B.target.value),
            children: [(0, pe.jsx)("option", {
              value: "",
              disabled: !0,
              children: "文字颜色"
            }), Object.entries(fA).map(([B, {
              label: Le
            }]) => (0, pe.jsx)("option", {
              value: B,
              children: Le
            }, B)), (0, pe.jsx)("option", {
              value: "default",
              children: "恢复默认颜色"
            })]
          })]
        }), (0, pe.jsx)("small", {
          children: "选中文字后设置格式，未选择时应用于整段"
        }), !!x.length && (0, pe.jsx)("div", {
          className: "inlineTextPreview",
          "aria-label": "格式预览",
          children: (0, pe.jsx)(Tt, {
            text: c,
            styles: x
          })
        })]
      }), _ && (0, pe.jsxs)("div", {
        className: "inlineTaskActions",
        children: [(0, pe.jsx)("button", {
          type: "submit",
          className: "btn primary small",
          disabled: I,
          children: "保存"
        }), (0, pe.jsx)("button", {
          type: "button",
          className: "btn small",
          disabled: I,
          onClick: () => p.setActive(null),
          children: "取消"
        })]
      }), _ && (u ?? 0) > 1 && (0, pe.jsxs)("small", {
        children: ["保存将同步更新这组 ", u, " 行"]
      }), t === "forecast" && (0, pe.jsx)("small", {
        children: "更新预计日期，原计划保留"
      }), E && (0, pe.jsx)("small", {
        role: "alert",
        children: E
      })]
    });
  return Xe;
};
var Ri = e => String(e ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
var Pi = e => e.replace(/&#x([a-f\d]+);/gi, (t, a) => String.fromCodePoint(parseInt(a, 16))).replace(/&#(\d+);/g, (t, a) => String.fromCodePoint(+a)).replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");
function wA(e) {
  let t = {};
  for (let a of e.matchAll(/([\w:]+)\s*=\s*["']([^"']*)["']/g)) t[a[1]] = Pi(a[2]);
  return t;
};
function Ua(e, t) {
  return Array.from(e.matchAll(new RegExp("<(?:[\\w]+:)?" + t + "\\b([^>]*?)(?:\\/\\s*>|>([\\s\\S]*?)<\\/(?:[\\w]+:)?" + t + "\\s*>)", "g"))).map(a => ({
    a: wA(a[1]),
    body: a[2] || ""
  }));
};
function C2(e) {
  return Ua(e, "t").map(t => Pi(t.body)).join("");
};
function Ga(e) {
  let t = 0;
  for (let a of e.replace(/\d/g, "")) t = t * 26 + a.charCodeAt(0) - 64;
  return t;
};
function Pn(e) {
  let t = "";
  for (; e > 0; e = Math.floor((e - 1) / 26)) t = String.fromCharCode(65 + (e - 1) % 26) + t;
  return t;
};
function Ba(e) {
  return Uint8Array.from(atob(e), t => t.charCodeAt(0));
};
function Hi(e) {
  let t = "";
  for (let a = 0; a < e.length; a += 16384) t += String.fromCharCode(...e.subarray(a, a + 16384));
  return btoa(t);
};
function mr(e) {
  if (e[0] !== 80 || e[1] !== 75) throw new Error("不是标准xlsx文件，可能被公司加密。请导出可读取的.xlsx底单。");
  let t;
  try {
    t = z2(e, {
      filter: A => A.originalSize < 3e7
    });
  } catch {
    throw new Error("Excel文件损坏或采用不支持的压缩格式");
  }
  let a = t["xl/workbook.xml"];
  if (!a) throw new Error("缺少Excel工作簿结构，请使用.xlsx文件");
  let l = Pu(a),
    n = Ua(Pu(t["xl/_rels/workbook.xml.rels"] || new Uint8Array()), "Relationship"),
    r = Ua(Pu(t["xl/sharedStrings.xml"] || new Uint8Array()), "si").map(A => C2(A.body)),
    u = [];
  for (let A of Ua(l, "sheet")) {
    let o = n.find(x => x.a.Id === A.a["r:id"]);
    if (!o) continue;
    let d = o.a.Target,
      f = d.startsWith("/") ? d.slice(1) : "xl/" + d.replace(/^\.\//, "");
    if (!t[f]) continue;
    let p = Pu(t[f]),
      c = [];
    for (let x of Ua(p, "row")) {
      let y = [];
      for (let L of Ua(x.body, "c")) {
        let v = Ga(L.a.r || "A") - 1,
          h = Ua(L.body, "v")[0]?.body ?? "";
        y[v] = L.a.t === "s" ? r[+h] ?? "" : L.a.t === "inlineStr" ? C2(L.body) : L.a.t === "b" ? h === "1" ? "是" : "否" : L.a.t === "str" ? Pi(h) : L.a.t === "e" ? "" : h !== "" && Number.isFinite(+h) ? +h : Pi(h);
      }
      c.push({
        row: +x.a.r || c.length + 1,
        values: y
      });
    }
    let m = Ua(p, "mergeCell").map(x => x.a.ref);
    u.push({
      name: A.a.name,
      path: f,
      rows: c,
      merges: m,
      xml: p
    });
  }
  if (!u.length) throw new Error("Excel中没有可读取的数据表");
  return {
    entries: t,
    sheets: u,
    date1904: Ua(l, "workbookPr")[0]?.a.date1904 === "1"
  };
};
function Hu(e) {
  let t = new Map(e.rows.map(a => [a.row, [...a.values]]));
  for (let a of e.merges) {
    let [l, n] = a.split(":");
    if (!n) continue;
    let r = Ga(l) - 1,
      u = Ga(n) - 1,
      A = +(l.match(/\d+/)?.[0] || 0),
      o = +(n.match(/\d+/)?.[0] || 0),
      d = t.get(A)?.[r] ?? "";
    if (!((o - A + 1) * (u - r + 1) > 1e4)) for (let f = A; f <= o; f++) {
      let p = t.get(f) || [];
      for (let c = r; c <= u; c++) (p[c] == null || p[c] === "") && (p[c] = d);
      t.set(f, p);
    }
  }
  return [...t].map(([a, l]) => ({
    row: a,
    values: l
  })).sort((a, l) => a.row - l.row);
};
function Xi(e) {
  return k2(e.entries, {
    level: 6
  });
};
function R2(e, t) {
  return e.replace(/<((?:\w+:)?)mergeCells\b[^>]*>[\s\S]*?<\/(?:\w+:)?mergeCells>/, (a, l) => t.length ? "<" + l + 'mergeCells count="' + t.length + '">' + t.map(n => "<" + l + 'mergeCell ref="' + Ri(n) + '"/>').join("") + "</" + l + "mergeCells>" : "");
};
function P2(e, t, a, l = []) {
  let n = new Map();
  for (let [A, o] of Object.entries(a)) {
    let d = A.match(/^[A-Z]+([1-9][0-9]*)$/)?.[1];
    if (!d) throw new Error("无效的单元格位置");
    n.has(d) || n.set(d, new Map()), n.get(d).set(A, o);
  }
  let r = t.xml.replace(/(<(?:\w+:)?row\b[^>]*?)(?:\/\s*>|>([\s\S]*?)<\/(?:\w+:)?row\s*>)/g, (A, o, d) => {
    let f = wA(o).r,
      p = n.get(f);
    if (!p) return A;
    n.delete(f);
    let c = (d || "").replace(/<(?:\w+:)?c\b([^>]*?)(?:\/\s*>|>[\s\S]*?<\/(?:\w+:)?c\s*>)/g, (L, v) => {
        let h = wA(v).r;
        if (!p.has(h)) return L;
        let S = p.get(h);
        return p.delete(h), "<c" + v.replace(/\s+t\s*=\s*(?:"[^"]*"|'[^']*')/g, "") + ' t="inlineStr"><is><t xml:space="preserve">' + Ri(S) + "</t></is></c>";
      }),
      m = [...p].sort(([L], [v]) => Ga(L) - Ga(v)).map(([L, v]) => '<c r="' + L + '" t="inlineStr"><is><t xml:space="preserve">' + Ri(v) + "</t></is></c>").join("");
    if (!m) return o + ">" + c + "</row>";
    let x = [...(c + m).matchAll(/<(?:\w+:)?c\b([^>]*?)(?:\/\s*>|>[\s\S]*?<\/(?:\w+:)?c\s*>)/g)].sort((L, v) => Ga(wA(L[1]).r) - Ga(wA(v[1]).r)).map(L => L[0]).join(""),
      y = c.replace(/<(?:\w+:)?c\b[^>]*?(?:\/\s*>|>[\s\S]*?<\/(?:\w+:)?c\s*>)/g, "");
    return o + ">" + x + y + "</row>";
  });
  if (n.size) throw new Error("有编辑行未在 Excel 底单中找到");
  let u = new Set(l);
  e.entries[t.path] = gA(u.size ? R2(r, t.merges.filter(A => !u.has(A))) : r);
};
var be = runtime;
function IA({
  projects: e,
  asOf: t,
  onOpen: a,
  title: l = "项目进度总览",
  action: n,
  buildingSave
}) {
  let r = e.map(u => ({
    ...u,
    ...Cn(u.rows, t)
  })).sort((u, A) => (buildingSave ? Number(!!A.blocked.length) - Number(!!u.blocked.length) : 0) || A.blocked.length + A.late.length - u.blocked.length - u.late.length);
  return (0, be.jsxs)("section", {
    className: "panel portfolioOverview",
    children: [(0, be.jsxs)("div", {
      className: "panelhead",
      children: [(0, be.jsx)("h2", {
        children: l
      }), (0, be.jsxs)("div", {
        className: "actions",
        children: [(0, be.jsxs)("small", {
          children: ["截至 ", t]
        }), n]
      })]
    }), (0, be.jsxs)("div", {
      className: "portfolioTotals",
      "aria-label": "项目风险汇总",
      children: [(0, be.jsxs)("span", {
        children: ["项目 / 计划 ", (0, be.jsx)("strong", {
          children: r.length
        })]
      }), (0, be.jsxs)("span", {
        "data-risk": "late",
        children: ["有滞后 ", (0, be.jsx)("strong", {
          children: r.filter(u => u.late.length).length
        })]
      }), (0, be.jsxs)("span", {
        "data-risk": "blocked",
        children: ["有瓶颈 ", (0, be.jsx)("strong", {
          children: r.filter(u => u.blocked.length).length
        })]
      })]
    }), (0, be.jsx)("div", {
      className: "portfolioGrid",
      children: r.map(u => {
        let A = u.total ? Math.round(u.done / u.total * 100) : 0,
          o = [...new Map([...u.blocked, ...u.late].map(f => [f.id, f])).values()].slice(0, 3),
          d = new Set(u.blocked.map(f => f.id));
        return (0, be.jsxs)("article", {
          className: "portfolioCard",
          "data-risk": u.blocked.length ? "blocked" : u.late.length ? "late" : void 0,
          children: [(0, be.jsxs)("div", {
            className: "portfolioCardHead",
            children: [(0, be.jsx)("h3", {
              children: u.name
            }), (0, be.jsx)("strong", {
              title: "节点完成率",
              children: u.total ? A + "%" : "—"
            })]
          }), (0, be.jsx)("div", {
            className: "portfolioBar",
            role: "progressbar",
            "aria-label": u.name + "节点完成率",
            "aria-valuenow": A,
            children: (0, be.jsx)("span", {
              style: {
                width: A + "%"
              }
            })
          }), (0, be.jsxs)("p", {
            className: "muted",
            children: ["已完成 ", u.done, " / ", u.total, " 个节点", u.missingDates ? " · " + u.missingDates + " 个未完成节点待确认日期" : ""]
          }), buildingSave && (0, be.jsx)(BuildingFinish, {
            project: u,
            onSave: buildingSave
          }), buildingSave && (0, be.jsx)(BuildingCardNotes, {
            project: u,
            asOf: t
          }), (0, be.jsxs)("div", {
            className: "portfolioMetrics",
            children: [(0, be.jsxs)("button", {
              className: "btn small danger",
              type: "button",
              onClick: () => a(u.id, "late"),
              children: ["滞后 ", u.late.length]
            }), (0, be.jsxs)("button", {
              className: "btn small portfolioBlock",
              type: "button",
              onClick: () => a(u.id, "blocked"),
              children: ["瓶颈 ", u.blocked.length]
            }), (0, be.jsx)("button", {
              className: "btn small",
              type: "button",
              onClick: () => a(u.id, "all"),
              children: "查看详细计划"
            }), buildingSave && (0, be.jsx)("button", {
              className: "btn small primary",
              type: "button",
              onClick: () => a(u.id, "weekly"),
              children: "周会重点"
            })]
          }), !buildingSave && !!o.length && (0, be.jsx)("ul", {
            children: o.map(f => (0, be.jsxs)("li", {
              children: [(0, be.jsx)("strong", {
                children: f.name
              }), (0, be.jsx)("span", {
                children: [d.has(f.id) ? "瓶颈" : "滞后", f.owner, f.due && f.due + " 到期"].filter(Boolean).join(" · ")
              }), f.bottleneck && (0, be.jsx)("span", {
                children: f.bottleneck
              })]
            }, f.id))
          })]
        }, u.id);
      })
    }), (0, be.jsx)("div", {
      className: "tablefoot",
      children: "进度按已完成节点数计算。滞后和瓶颈可能涉及同一节点。"
    })]
  });
};
var QS = /^(?:状态|任务状态|当前任务状态|跟进状态|目前状态|完成情况)(?:[（(].*[）)])?$/;
var _S = /^(?:预计|计划)?(?:完成|结束)(?:日期|时间)$|^投用$|^日期$/;
var $S = /^(?:最新|调整后|更新后).*(?:完成|结束)(?:日期|时间)$/;
var eg = /^实际(?:完成|结束)(?:日期|时间)$/;
var tg = /^(?:完成比例|完成率|完成进度|进度)(?:[（(].*[）)])?$/;
var Sp = /^(?:完成|已完成|延期完成|按期完成|按时完成|已解决|已处理|已关闭|已验收|已投用|已上线)[。！!]?$/;
var ag = /^(?:受阻|已受阻|暂停|已暂停|滞后|已滞后|延期|已延期|停滞)(?:$|[:：\s])/;
var lg = /^(?:无|暂无|已解决|已解除|[—/\-]+)$/;
function V2(e) {
  let t = e.trim().replace(/[（(]\s*(\d{4}[./-]\d{1,2}[./-]\d{1,2})\s*[）)]$/, "$1"),
    a = t.match(/^\d{4}[./-]\d{1,2}[./-]\d{1,2}\s*[-~至～]\s*(\d{4}[./-]\d{1,2}[./-]\d{1,2})$/);
  if (a) return iA(a[1]);
  let n = t.split(/\n/).map(r => r.trim()).filter(Boolean).map(iA);
  return n.every(Boolean) && n.at(-1) || "";
};
function D2(e, t = {}, building = false) {
  let a = e.columns,
    l = ["三级子项目", "具体事项", "具体内容", "精益项目", "问题描述", "工作内容", "项目阶段", "关键任务", "实施内容", "事项", "项目"],
    n = l.flatMap(m => a.filter(x => x.label === m)),
    r = a.filter(m => QS.test(m.label)),
    u = a.filter(m => $S.test(m.label)),
    A = a.filter(m => _S.test(m.label)),
    o = a.filter(m => eg.test(m.label)),
    d = a.filter(m => tg.test(m.label)),
    f = a.filter(m => /^(?:责任人|负责人|跟进人|生产联系人|责任领导)$/.test(m.label)),
    p = a.filter(m => /^(?:瓶颈|卡点|阻碍)/.test(m.label)),
    c = a.find(m => /目前进度|最新进度|进度跟进|最新反馈|^目前状态|^进度$/.test(m.label)) || a.find(m => /^(?:进度更新\d|(?:\d{4}\.)?\d{1,2}\.\d{1,2}$)/.test(m.label));
  return e.records.flatMap(m => {
    let x = O => O.map(g => (m.values[g.index] || "").trim()).filter(Boolean),
      y = x(n).find(O => !l.includes(O) && O !== "—");
    if (m.values.filter(Boolean).length > 3 && /^[一二三四五六七八九十]+、/.test(m.values[0]) && m.values[0] === m.values[1] && m.values[1] === m.values[2]) return [];
    let L = t[e.name]?.[m.row];
    if (!y) return [];
    let v = x([...u, ...A]),
      h = [...x(r), ...v].find(O => Sp.test(O) || ag.test(O)),
      S = L?.feedback ?? (c && m.values[c.index]),
      w = L?.completion === 100 || x(d).some(O => /^100\s*%$/.test(O)),
      k = !!h && Sp.test(h) || !!S && Sp.test(S.trim()),
      E = L?.status || (w || k ? "已完成" : h) || "",
      b = (building ? L?.bottleneck : "") || x(p).find(O => !lg.test(O)) || Fc(S),
      I = v.length ? v : x(a.filter(O => O.label === "起止时间"));
    return [{
      id: m.row,
      name: y,
      status: E,
      owner: x(f)[0],
      due: V2(I[0] || ""),
      actual: dA(...x(o)),
      bottleneck: b,
      ...(building ? {
        starred: L?.starred,
        feedback: S
      } : {})
    }];
  });
};
var xa = React;
var st = runtime;
function Xn({
  history: e = [],
  original: t = []
}) {
  let a = e.length + t.length;
  return a ? (0, st.jsxs)("details", {
    className: "civilProgressHistory",
    onClick: l => l.stopPropagation(),
    children: [(0, st.jsxs)("summary", {
      children: [(0, st.jsx)(el, {
        size: 14,
        "aria-hidden": "true"
      }), "更新历史（", a, "）"]
    }), (0, st.jsxs)("ol", {
      children: [e.map(({
        at: l,
        before: n,
        after: r,
        label: u
      }, A) => (0, st.jsxs)("li", {
        children: [(0, st.jsx)("time", {
          dateTime: l,
          children: new Date(l).toLocaleString("zh-CN", {
            timeZone: "Asia/Shanghai",
            hour12: !1
          })
        }), u && (0, st.jsx)("div", {
          children: u
        }), (0, st.jsxs)("dl", {
          children: [(0, st.jsx)("dt", {
            children: "更新前"
          }), (0, st.jsx)("dd", {
            children: (0, st.jsx)(Tt, {
              text: n.text || "未填写",
              styles: n.styles
            })
          }), (0, st.jsx)("dt", {
            children: "更新后"
          }), (0, st.jsx)("dd", {
            children: (0, st.jsx)(Tt, {
              text: r.text || "未填写",
              styles: r.styles
            })
          })]
        })]
      }, l + ":" + A)), t.map(({
        label: l,
        content: n
      }, r) => (0, st.jsx)("li", {
        children: (0, st.jsxs)("dl", {
          children: [(0, st.jsxs)("dt", {
            children: ["原表 · ", l]
          }), (0, st.jsx)("dd", {
            children: n
          })]
        })
      }, "original:" + r))]
    })]
  }) : (0, st.jsx)("span", {
    className: "muted",
    children: "暂无记录"
  });
};
var gp = React;
var vr = runtime;
function hr({
  label: e,
  starred: t,
  onToggle: a
}) {
  let [l, n] = (0, gp.useState)(!1),
    [r, u] = (0, gp.useState)(""),
    A = t ? "取消星标" : "标星";
  if(!React.useContext(Access))return t?"★":null;
  return (0, vr.jsxs)("div", {
    className: "starControl",
    children: [(0, vr.jsx)("button", {
      type: "button",
      className: "civilStar",
      "aria-pressed": !!t,
      title: A,
      "aria-label": A + " · " + e,
      disabled: l,
      onClick: async o => {
        if (o.stopPropagation(), !l) {
          n(!0), u("");
          try {
            await a();
          } catch (d) {
            u(d instanceof Error ? d.message : "星标保存失败");
          } finally {
            n(!1);
          }
        }
      },
      children: t ? (0, vr.jsx)(sA, {
        size: 16,
        fill: "currentColor",
        "aria-hidden": "true"
      }) : (0, vr.jsx)("span", {
        children: "标星"
      })
    }), r && (0, vr.jsx)("small", {
      role: "alert",
      children: r
    })]
  });
};
function OA(e) {
  return /进度|反馈|完成情况|解决结果|进展|跟进|现状|^(?:\d{4}[./-])?\d{1,2}[./-]\d{1,2}$/.test(e);
};
var U2 = e => String(e ?? "").normalize("NFKC").toLowerCase();
function Mn(e, t) {
  let a = U2(e).trim().split(/\s+/).filter(Boolean);
  if (!a.length) return !0;
  let l = t.map(n => U2(n).replace(/\s+/g, "")).join(" ");
  return a.every(n => l.includes(n));
};
var Al = runtime;
var qn = {
    query: "",
    owner: "",
    onlyOpen: !1
  };
function Di({
  query: e,
  owner: t
}, a, l) {
  return Mn(e, [...a, ...l]) && Mn(t, l);
};
function Na(e) {
  return e !== "已关闭" && !ea(e);
};
function ji({
  total: e,
  open: t,
  onlyOpen: a,
  onToggle: l,
  unit: n = "条"
}) {
  return (0, Al.jsxs)("div", {
    className: "followupCount",
    children: [(0, Al.jsx)("button", {
      type: "button",
      className: "btn small" + (a ? " primary" : ""),
      "aria-pressed": a,
      onClick: l,
      children: "仅看未完成"
    }), (0, Al.jsxs)("span", {
      "aria-live": "polite",
      children: ["匹配 ", e, " ", n, " · 未完成 ", t, " ", n]
    })]
  });
};
function kA({
  filters: e,
  onChange: t,
  total: a,
  open: l
}) {
  return (0, Al.jsxs)("div", {
    className: "followupSearch",
    children: [(0, Al.jsx)("input", {
      type: "search",
      "aria-label": "模糊搜索事项",
      placeholder: "搜索事项、部门或进度…",
      value: e.query,
      onChange: n => t({
        ...e,
        query: n.target.value
      })
    }), (0, Al.jsx)("input", {
      type: "search",
      "aria-label": "按负责人模糊搜索",
      placeholder: "输入负责人姓名关键词",
      value: e.owner,
      onChange: n => t({
        ...e,
        owner: n.target.value
      })
    }), (0, Al.jsx)(ji, {
      total: a,
      open: l,
      onlyOpen: e.onlyOpen,
      onToggle: () => t({
        ...e,
        onlyOpen: !e.onlyOpen
      })
    }), (e.query || e.owner || e.onlyOpen) && (0, Al.jsx)("button", {
      type: "button",
      className: "btn small",
      onClick: () => t(qn),
      children: "清空筛选"
    })]
  });
};
var zA = runtime;
function Jl({
  value: e
}) {
  return (0, zA.jsxs)("div", {
    className: "progressrow",
    children: [(0, zA.jsx)("div", {
      className: "progressbar",
      children: (0, zA.jsx)("span", {
        style: {
          width: (e ?? 0) + "%"
        }
      })
    }), e == null ? "未填" : Math.round(e) + "%"]
  });
};
var G2 = {
    泽宇工程建设进度表: {
      header: 2,
      fields: [6, 1, 4, 5, 7],
      require: [6]
    },
    土建验收计划: {
      header: 2,
      fields: [3, 0, 7, 8, 5],
      require: [3]
    },
    楚天设备问题汇总表: {
      header: 1,
      fields: [5, 2, 8, 11, 7, 1],
      require: [5]
    },
    三期项目进度表: {
      header: 2,
      fields: [2, 1, 3, 4, 5],
      require: [2]
    },
    自动化项目: {
      header: 1,
      first: 3,
      fields: [1, 2, 3, 4, 5, 6, 7, 8],
      require: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
      showAll: !0,
      widths: {
        1: 300,
        2: 118,
        3: 138,
        4: 182,
        5: 118,
        6: 146,
        7: 120,
        8: 320
      },
      labels: {
        0: "序号",
        1: "精益项目",
        2: "完成招标",
        3: "完成合同签订",
        4: "完成项目安装及调试",
        5: "完成确认",
        6: "投用"
      }
    },
    "注射剂车间（XIV）项目": {
      header: 3,
      fields: [1, 2, 3, 4, 5, 6, 7, 8, 9],
      require: [4],
      showAll: !0,
      widths: {
        1: 90,
        2: 115,
        3: 105,
        4: 115,
        5: 120,
        6: 115,
        7: 430,
        8: 82,
        9: 170
      }
    },
    "注射剂车间（XV）项目": {
      header: 3,
      fields: [1, 2, 3, 4, 5, 6, 7, 8, 9],
      require: [4],
      showAll: !0,
      widths: {
        1: 90,
        2: 115,
        3: 105,
        4: 115,
        5: 120,
        6: 115,
        7: 430,
        8: 82,
        9: 170
      }
    },
    MES系统: {
      header: 2,
      fields: [1, 3, 4, 7, 8, 9],
      require: [1, 2, 4, 7, 9, 10],
      labels: {
        0: "序号或阶段",
        1: "工作内容",
        2: "工作分类",
        3: "参与部门或类别"
      }
    },
    "WMS系统-（立库&平库）-甘特图": {
      header: 4,
      fields: [1, 0, 2, 3, 4],
      require: [1]
    },
    "WMS系统-（立库&平库）-甘特图（按周）": {
      header: 4,
      first: 6,
      fields: [1, 0, 2, 3, 4, 5],
      require: [1]
    },
    APS系统整改计划: {
      header: 1,
      fields: [2, 0, 5, 1, 3, 6],
      require: [2, 3],
      labels: {
        6: "补充说明"
      }
    },
    固体车间: {
      header: 2,
      fields: [2, 1, 4, 3, 5],
      require: [2]
    }
  };
var rg = {
    泽宇工程建设进度表: [1, 2, 3, 6],
    土建验收计划: [0, 2, 3],
    楚天设备问题汇总表: [2, 3, 5],
    三期项目进度表: [1, 2],
    自动化项目: [1],
    "注射剂车间（XIV）项目": [1, 2, 3, 4],
    "注射剂车间（XV）项目": [1, 2, 3, 4],
    MES系统: [1, 2],
    "WMS系统-（立库&平库）-甘特图": [1],
    "WMS系统-（立库&平库）-甘特图（按周）": [1],
    APS系统整改计划: [0, 2, 3],
    固体车间: [1, 2]
  };
function B2(e) {
  let [t, a] = e.split(":"),
    l = n => Number(n.match(/\d+$/)?.[0]);
  return {
    ref: e,
    anchor: t,
    first: l(t),
    last: l(a || t),
    left: Ga(t) - 1,
    right: Ga(a || t) - 1
  };
};
function N2(e, t) {
  return e.merges.filter(a => {
    let {
      first: l,
      last: n,
      left: r,
      right: u
    } = B2(a);
    if (r !== u || l === n) return !1;
    let A = Pn(r + 1);
    for (let o = l + 1; o <= n; o++) if (Object.hasOwn(t, A + o)) return !0;
    return !1;
  });
};
function isWideProgressColumn(label) {
  return /进度反馈|最新反馈|进展|进度跟进|跟进情况|进度更新|目前进度|目前状态|详细活动|解决结果|^(?:20\d{2}[./-])?\d{1,2}[./-]\d{1,2}$/.test(label);
};
function compactProgressWidths(columns) {
  const current = (columns.find(col => isWideProgressColumn(col.label)) || columns.find(col => /^备注说明$/.test(col.label)))?.index;
  return columns.map((col, index) => {
    const label = col.label;
    const width = col.index === current ? 540 : /日期|时间/.test(label) ? 98 : /联系人|负责人|责任人|部门|区域|位置|优先|序号|状态|天数/.test(label) ? 78 : index === 0 ? Math.max(140, Math.min(220, col.width)) : isWideProgressColumn(label) ? 122 : Math.max(74, Math.round(col.width * .79));
    return {
      ...col,
      width
    };
  });
};
function xr(e, t, a = {}) {
  let l = mr(e),
    n = t === 7 ? ["泽宇工程建设进度表", "土建验收计划"] : Object.keys(G2).slice(2),
    r = l.sheets.filter(u => n.includes(u.name)).map(u => {
      let A = G2[u.name],
        o = Hu(u),
        d = a[u.name],
        f = ug(u, d),
        p = f.merges.map(B2),
        c = f === u ? o : Hu(f),
        m = new Map(c.map(O => [O.row, O.values])),
        x = c.find(O => O.row === A.header)?.values || [],
        y = c.find(O => O.row === A.header + 1)?.values || [],
        L = u.name.endsWith("（按周）"),
        v = O => A.labels?.[O] || (L && O >= 6 && y[O] ? [x[O], y[O]].filter(Boolean).join(" ") : String(x[O] || (O >= 10 && u.name.startsWith("注射剂车间") ? "补充信息 " + (O - 9) : "补充信息 " + (O + 1)))),
        h = new Set(u.rows.filter(O => O.values.some((g, R) => !/^序号$/.test(v(R)) && String(g ?? "").trim())).map(O => O.row)),
        S = o.filter(O => O.row >= (A.first || A.header + 1) && (t === 8 && h.has(O.row) || A.require.some(g => String(O.values[g] ?? "").trim()) || u.name.startsWith("注射剂车间") && O.values.slice(5, 12).some(g => String(g ?? "").trim()))).map(O => {
          let g = (m.get(O.row) || O.values).map((R, N) => {
            if (R == null || R === "") return "";
            if (t === 8 && d) {
              let se = p.find(_ => O.row >= _.first && O.row <= _.last && N >= _.left && N <= _.right);
              if (Object.hasOwn(d, Pn(N + 1) + O.row) || se && Object.hasOwn(d, se.anchor)) return String(R);
            }
            if (typeof R == "number" && R > 3e4 && R < 7e4 && /日期|时间|完成招标|完成合同|完成安装|完成确认|投用/.test(v(N))) {
              let se = Date.UTC(l.date1904 ? 1904 : 1899, l.date1904 ? 0 : 11, l.date1904 ? 1 : 30);
              return new Date(se + Math.floor(R) * 864e5).toISOString().slice(0, 10);
            }
            return String(R).trim().replace(/@(\S+?)\([^)]*\)/g, "$1");
          });
          return {
            row: O.row,
            values: g
          };
        }),
        w = [...S, ...o.filter(O => O.row >= (A.first || A.header + 1))].flatMap(O => O.values.flatMap((g, R) => g ? [R] : [])),
        k = O => (t !== 8 || !/^序号$/.test(v(O))) && !(u.name === "注射剂车间（XIV）项目" && /^补充信息/.test(v(O))),
        E = A.fields.filter(k),
        b = Array.from(new Set([...E, ...Array.from(new Set(w)).sort((O, g) => O - g)])).filter(k),
        I = b.map(O => ({
          index: O,
          label: u.name === "自动化项目" && O === 8 ? "最新进度反馈（" + v(O) + "）" : v(O),
          width: A.widths?.[O] || (/目前进度|进度跟进|^11\.19$|^2026[.\/-]11[.\/-]12$|目前状态/.test(v(O)) ? 390 : /具体内容|具体事项|问题描述|备注/.test(v(O)) ? 205 : 110)
        }));
      return {
        name: u.name,
        columns: compactProgressWidths(I),
        main: A.showAll ? b : E,
        expanded: !!A.showAll,
        records: S,
        grouping: rg[u.name],
        merges: p,
        sourceRows: new Set(u.rows.map(O => O.row))
      };
    });
  if (!r.some(u => u.records.length)) throw new Error("未找到对应的项目进度工作表，请确认底单类型及工作表名称。");
  return r;
};
function ug(e, t) {
  if (!t) return e;
  let a = new Map(e.rows.map(n => [n.row, [...n.values]]));
  for (let [n, r] of Object.entries(t)) {
    let u = Number(n.match(/\d+$/)?.[0]);
    if (!u) continue;
    let A = a.get(u) || [];
    A[Ga(n) - 1] = r, a.set(u, A);
  }
  let l = new Set(N2(e, t));
  return {
    ...e,
    merges: e.merges.filter(n => !l.has(n)),
    rows: [...a].map(([n, r]) => ({
      row: n,
      values: r
    }))
  };
};
function W2(e, t, a) {
  return e.merges.find(l => t >= l.first && t <= l.last && a >= l.left && a <= l.right);
};
function Lp(e, t) {
  return !e.grouping.includes(t);
};
function Ui(e, t, a) {
  let l = W2(e, t, a);
  return l && !(l.left === l.right && Lp(e, a)) ? l.anchor : Pn(a + 1) + t;
};
function J2(e, t, a, l, n) {
  let r = W2(e, a, l),
    u = Pn(l + 1);
  if (r && r.left === r.right && Lp(e, l)) {
    let A = e.records.find(o => o.row === r.first)?.values[l] || "";
    for (let o = r.first; o <= r.last; o++) {
      if (!e.sourceRows.has(o)) continue;
      let d = e.records.find(f => f.row === o)?.values[l] ?? A;
      t[u + o] ??= d;
    }
  }
  t[Ui(e, a, l)] = n;
};
function F2(e) {
  let t = e.name.startsWith("注射剂车间"),
    a = new Map();
  for (let {
    index: l
  } of e.columns) {
    let n = new Map(),
      r = "",
      u = 0,
      A = [];
    for (let o of e.records) {
      let d = o.values[l] || "",
        f = t && l >= 1 && l <= 4 ? o.values.slice(1, l) : [],
        p = JSON.stringify([d, ...f]);
      (Lp(e, l) || !d || /^(?:[／/—–-]+|无|暂无|不适用|N\/?A)$/i.test(d) || p !== r || o.row !== u + 1) && (A = []), A.push(o.row), n.set(o.row, A), r = p, u = o.row;
    }
    a.set(l, n);
  }
  return a;
};
function Z2(e, t) {
  if (!Object.keys(t).length) return e;
  let a = mr(e);
  for (let l of a.sheets) {
    let n = t[l.name];
    n && P2(a, l, n, N2(l, n));
  }
  return Xi(a);
};
var V = runtime;
function buildingWeek(date) {
  const day = new Date(date + "T00:00:00Z");
  day.setUTCDate(day.getUTCDate() - (day.getUTCDay() + 6) % 7);
  return day.toISOString().slice(0, 10);
};
function BuildingFinish({
  project,
  onSave
}) {
  const value = project.meta?.finish || "";
  const hint = project.rows.map(row => row.due).filter(Boolean).sort().at(-1);
  const h = V.jsx,
    j = V.jsxs;
  return j("div", {
    className: "buildingFinish",
    children: [h("span", {
      children: "项目总完成时间"
    }), h(Ul, {
      children: h(ut, {
        record: {
          id: project.id,
          goalDate: value
        },
        field: "goalDate",
        fieldLabel: "项目总完成时间",
        allowed: !!onSave,
        save: (_id, _version, patch) => onSave(project.id, "finish", patch.goalDate),
        children: value || "待确认"
      })
    }), !value && hint && h("small", {
      children: "底单最晚节点参考 " + hint
    })]
  });
};
function BuildingCardNotes({
  project,
  asOf
}) {
  const notes = project.meta?.weekly?.[buildingWeek(asOf)];
  if (!notes?.progress && !notes?.decision) return null;
  return V.jsxs("div", {
    className: "buildingCardNotes",
    children: [notes.progress && V.jsxs("p", {
      children: [V.jsx("strong", {
        children: "本周进展 "
      }), notes.progress]
    }), notes.decision && V.jsxs("p", {
      children: [V.jsx("strong", {
        children: "提请协调 "
      }), notes.decision]
    })]
  });
};
function BuildingWeekly({
  projects,
  asOf,
  onOpen,
  onRow,
  onSave
}) {
  const h = V.jsx,
    j = V.jsxs;
  const week = buildingWeek(asOf);
  const [filter, setFilter] = xa.useState("blocked");
  const report = projects.map(project => ({
    project,
    risk: Cn(project.rows, asOf)
  }));
  const blocked = report.flatMap(({
    project,
    risk
  }) => risk.blocked.map(row => ({
    project,
    row,
    kind: "瓶颈"
  })));
  const delayed = report.flatMap(({
    project,
    risk
  }) => risk.late.filter(row => !risk.blocked.some(item => item.id === row.id)).map(row => ({
    project,
    row,
    kind: "滞后"
  })));
  const starred = report.flatMap(({
    project,
    risk
  }) => project.rows.filter(row => row.starred && !ea(row.status) && !(row.actual && row.actual <= asOf)).map(row => ({
    project,
    row,
    kind: risk.blocked.some(item => item.id === row.id) ? "瓶颈" : "重点"
  })));
  const items = {
    blocked,
    delayed,
    starred
  }[filter].sort((a, b) => (a.row.due || "9999").localeCompare(b.row.due || "9999"));
  const project = onRow ? projects[0] : null;
  const notes = project?.meta?.weekly?.[week] || {};
  return j("section", {
    className: "panel buildingWeekly",
    children: [j("div", {
      className: "panelhead",
      children: [h("h2", {
        children: project ? "项目周会重点" : "工程建设周会速览"
      }), h("small", {
        children: "统计截止 " + asOf
      })]
    }), project && j("div", {
      className: "buildingNotes",
      children: [h(BuildingFinish, {
        project,
        onSave
      }), ...[["progress", "本周进展"], ["decision", "提请协调 / 决策"]].map(([field, label]) => j("div", {
        children: [h("strong", {
          children: label
        }), h(Ul, {
          children: h(ut, {
            record: {
              id: project.id + week + field,
              projectCell: notes[field] || ""
            },
            field: "projectCell",
            allowed: !!onSave,
            fieldLabel: label,
            save: (_id, _version, patch) => onSave(project.id, field, patch.projectCell, week),
            children: notes[field] || "点击填写"
          })
        })]
      }, field))]
    }), h("div", {
      className: "tabs",
      children: [["blocked", "待解瓶颈", blocked], ["starred", "标星重点", starred], ["delayed", "其他滞后", delayed]].map(([key, label, rows]) => h("button", {
        type: "button",
        className: "tab" + (filter === key ? " active" : ""),
        "aria-pressed": filter === key,
        onClick: () => setFilter(key),
        children: label + " " + rows.length
      }, key))
    }), items.length ? j("div", {
      className: "tablewrap buildingRiskTable",
      children: [j("table", {
        className: "dataTable",
        children: [h("thead", {
          children: h("tr", {
            children: ["项目 / 节点", "责任人", "节点完成时间", "瓶颈原因 / 最新进展", "操作"].map(label => h("th", {
              scope: "col",
              children: label
            }, label))
          })
        }), h("tbody", {
          children: items.map(({
            project,
            row,
            kind
          }) => j("tr", {
            children: [j("td", {
              children: [h("strong", {
                children: row.name
              }), h("small", {
                className: "buildingRiskProject",
                children: project.name + " · " + kind
              })]
            }), h("td", {
              children: row.owner || "待补充"
            }), h("td", {
              children: row.due || "待确认"
            }), h("td", {
              className: "buildingRiskText",
              children: row.bottleneck || row.feedback || "待补充"
            }), h("td", {
              children: h("button", {
                type: "button",
                className: "btn small",
                onClick: () => onRow ? onRow(row.id) : onOpen(project.id, "weekly", row.id),
                children: "查看节点"
              })
            })]
          }, JSON.stringify([project.id, row.id])))
        })]
      })]
    }) : h("p", {
      className: "buildingEmpty",
      children: filter === "blocked" ? "暂无登记或识别到的瓶颈。打开节点详情可登记瓶颈原因。" : "暂无此类事项。"
    })]
  });
};
function wp({
  asOf: e,
  number: t,
  source: a,
  onReplace: l,
  edits: n = {},
  version: r = 0,
  onEdit: u,
  followup: A = {},
  onFollowup: o,
  buildingReports,
  onBuildingSave
}) {
  let d = a,
    f = (0, xa.useMemo)(() => xr(Ba(d.base64), t, n), [d.base64, t, n]),
    [p, c] = (0, xa.useState)(t === 8 ? "三期项目进度表" : "泽宇工程建设进度表"),
    [m, x] = (0, xa.useState)(null),
    [y, L] = (0, xa.useState)(qn),
    [v, h] = (0, xa.useState)(!1),
    [S, w] = (0, xa.useState)(null),
    [k, E] = (0, xa.useState)(""),
    [b, I] = (0, xa.useState)(!1),
    O = (0, xa.useMemo)(() => f.map(z => ({
      id: z.name,
      name: z.name,
      rows: D2(z, A, t === 8),
      meta: buildingReports && Object.hasOwn(buildingReports, z.name) ? buildingReports[z.name] : undefined
    })), [f, A, t, buildingReports]);
  function g(z, j, row = null) {
    c(z), x(j), L(qn), w(row), h(!1);
  }
  let R = f.find(z => z.name === p) || f[0],
    N = t === 8,
    se = A[R.name] || {},
    _ = (0, xa.useMemo)(() => F2(R), [R]),
    fe = R.records.find(z => z.row === S),
    Re = (0, xa.useMemo)(() => new Map(R.columns.map(z => {
      let j = new Map();
      for (let K of R.records) {
        let xe = Ui(R, K.row, z.index),
          Pe = j.get(xe) || [];
        Pe.push(K.row), j.set(xe, Pe);
      }
      return [z.index, j];
    })), [R]),
    D = v ? R.columns : R.columns.filter(z => R.main.includes(z.index)),
    J = R.columns.filter(z => /状态(?:[（(].*[）)])?$|^完成情况$/.test(z.label)),
    re = R.columns.filter(z => /责任人|负责人|跟进人|执行人|联系人|责任方|经办人|owner/i.test(z.label)),
    Y = z => se[z]?.status,
    F = z => {
      let j = Y(z.row);
      return j ? Na(j) : J.every(K => Na(z.values[K.index]));
    },
    Z = Cn(O.find(z => z.id === R.name)?.rows || [], e),
    Be = m === "late" ? new Set(Z.late.map(z => z.id)) : m === "blocked" ? new Set(Z.blocked.map(z => z.id)) : null,
    ce = R.records.filter(z => (!Be || Be.has(z.row)) && Di(y, [...R.columns.map(j => z.values[j.index]), se[z.row]?.feedback, Y(z.row)], re.map(j => z.values[j.index]))),
    ne = ce.filter(F).length,
    Xe = y.onlyOpen ? ce.filter(F) : ce,
    B = new Set(Xe.filter(z => {
      let j = Y(z.row);
      return j ? ea(j) : J.some(K => ea(z.values[K.index]));
    }).map(z => z.row)),
    Le = N && (!D.some(z => OA(z.label)) || Object.values(se).some(z => z.feedback !== void 0));
  async function ra(z) {
    I(!0), E("");
    try {
      if (z.size > 5 * 1024 * 1024) throw new Error("底单不能超过 5 MB");
      let j = new Uint8Array(await z.arrayBuffer());
      if (xr(j, t), (Object.keys(n).length || Object.keys(A).length) && !window.confirm("更新底单会替换本地进度。请确认已保留原始工作簿。确定更新？")) return;
      await l({
        name: z.name,
        base64: Hi(j)
      }), L(qn), w(null);
    } catch (j) {
      E(j instanceof Error ? j.message : "导入失败");
    } finally {
      I(!1);
    }
  }
  function Vt() {
    try {
      E("");
      let z = Z2(Ba(d.base64), n),
        j = URL.createObjectURL(new Blob([z], {
          type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        })),
        K = document.createElement("a");
      K.href = j, K.download = d.name, K.click(), setTimeout(() => URL.revokeObjectURL(j), 1e3);
    } catch (z) {
      E(z instanceof Error ? z.message : "下载失败");
    }
  }
  function Nt(z, j, K) {
    let xe = z.values[j.index] || "",
      Pe = Re.get(j.index),
      we = [...new Set(K.flatMap(Xt => Pe.get(Ui(R, Xt, j.index)) || [Xt]))],
      Ne = isWideProgressColumn(j.label),
      ke = N && !/时间|日期|天数|^序号/.test(j.label) ? se[z.row]?.styles?.[j.index] || [] : void 0,
      Ha = Ne || xe.includes(`
`) || xe.length > 42 || j.width >= 185 || /责任人|负责人|部门|联系人/.test(j.label) ? "projectCell" : "projectShortCell";
    return (0, V.jsx)(ut, {
      record: {
        id: z.row + ":" + j.index,
        [Ha]: xe,
        version: r
      },
      field: Ha,
      fieldLabel: j.label,
      affectedRows: we.length,
      allowed: !0,
      formatting: ke,
      save: (Xt, il, Wt, EA) => u({
        sheet: R.name,
        rows: we,
        column: j.index,
        value: Wt[Ha],
        version: il,
        styles: EA
      }),
      children: (0, V.jsx)("span", {
        className: "progressBookPreview",
        children: (0, V.jsx)(Tt, {
          text: xe || "—",
          styles: ke || []
        })
      })
    });
  }
  function Dt(z, j) {
    let K = se[z],
      xe = K?.[j] ?? "",
      Pe = j === "feedback" || j === "bottleneck",
      we = j === "completion",
      Ne = we ? "progress" : Pe ? "projectCell" : "projectStatus",
      ke = j === "feedback" ? K?.styles?.feedback || [] : void 0;
    return (0, V.jsx)(ut, {
      record: {
        id: String(z),
        [Ne]: xe,
        version: r
      },
      field: Ne,
      allowed: !0,
      fieldLabel: we ? "完成比例" : j === "bottleneck" ? "瓶颈原因" : Pe ? "进度反馈" : "跟进状态",
      formatting: ke,
      save: (Ha, Xt, il, Wt) => o({
        sheet: R.name,
        row: z,
        field: j,
        value: il[Ne],
        version: Xt,
        styles: Wt
      }),
      children: we ? (0, V.jsx)(Jl, {
        value: K?.completion ?? (B.has(z) ? 100 : K?.status === "未启动" ? 0 : null)
      }) : (0, V.jsx)("span", {
        className: "progressBookPreview",
        children: (0, V.jsx)(Tt, {
          text: String(xe || "—"),
          styles: ke || []
        })
      })
    });
  }
  let P = (0, V.jsx)(cr, {
    scope: m === null ? "全部工作表" : R.name + " · 工作表全量",
    asOf: e,
    groups: (m === null ? O : O.filter(z => z.id === R.name)).map(z => ({
      label: z.name,
      rows: z.rows
    }))
  }, m === null ? "overview" : R.name);
  return m === null ? (0, V.jsxs)(V.Fragment, {
    children: [N && (0, V.jsx)(BuildingWeekly, {
      projects: O,
      asOf: e,
      onOpen: g
    }), (0, V.jsx)(IA, {
      projects: O,
      asOf: e,
      onOpen: g,
      buildingSave: N ? onBuildingSave : undefined
    }), P]
  }) : (0, V.jsxs)(V.Fragment, {
    children: [N && (0, V.jsx)(BuildingWeekly, {
      projects: O.filter(project => project.id === R.name),
      asOf: e,
      onRow: w,
      onSave: onBuildingSave
    }, R.name), (0, V.jsxs)("section", {
      className: "panel",
      children: [(0, V.jsxs)("div", {
        className: "panelhead",
        children: [(0, V.jsxs)("div", {
          children: [(0, V.jsxs)("h2", {
            children: [R.name, " · ", m === "late" ? "滞后节点" : m === "blocked" ? "瓶颈节点" : m === "weekly" ? "周会重点" : "详细计划"]
          }), (0, V.jsx)("small", {
            children: d.name
          })]
        }), (0, V.jsxs)("button", {
          type: "button",
          className: "btn projectOverviewBack",
          onClick: () => x(null),
          children: [(0, V.jsx)(sr, {
            size: 19,
            "aria-hidden": "true"
          }), "返回项目总览"]
        })]
      }), (0, V.jsx)("div", {
        className: "tabs",
        children: f.map(z => (0, V.jsxs)("button", {
          type: "button",
          className: "tab " + (R.name === z.name ? "active" : ""),
          onClick: () => g(z.name, N ? "weekly" : "all"),
          children: [z.name, (0, V.jsx)("span", {
            className: "pillcount",
            children: z.records.length
          })]
        }, z.name))
      }), (0, V.jsxs)("div", {
        className: "toolbar",
        children: [m !== "all" && (0, V.jsx)("button", {
          type: "button",
          className: "btn small",
          onClick: () => g(R.name, "all"),
          children: "查看详细计划"
        }), N && m !== "weekly" && (0, V.jsx)("button", {
          type: "button",
          className: "btn small",
          onClick: () => g(R.name, "weekly"),
          children: "收起详细计划"
        }), l && (0, V.jsxs)("label", {
          className: "btn small",
          children: [b ? "导入中…" : "更新底单", (0, V.jsx)("input", {
            className: "progressBookFile",
            "aria-label": "更新底单",
            type: "file",
            accept: ".xlsx",
            disabled: b,
            onChange: z => {
              let j = z.target.files?.[0];
              j && ra(j), z.target.value = "";
            }
          })]
        }), t === 8 && !R.expanded && R.columns.length > R.main.length && (0, V.jsx)("button", {
          type: "button",
          className: "btn small",
          "aria-pressed": v,
          onClick: () => h(z => !z),
          children: v ? "仅显示主要字段" : "显示全部字段"
        }), (0, V.jsxs)("button", {
          className: "btn small",
          onClick: Vt,
          children: [(0, V.jsx)(Ra, {
            size: 14
          }), "下载底单"]
        })]
      }), m !== "weekly" && (0, V.jsx)(kA, {
        filters: y,
        onChange: L,
        total: ce.length,
        open: ne
      }), k && (0, V.jsx)("p", {
        className: "notice warn",
        role: "alert",
        children: k
      }), (0, V.jsxs)(Ul, {
        children: [m !== "weekly" && (0, V.jsxs)("div", {
          className: "tablewrap",
          tabIndex: 0,
          role: "region",
          "aria-label": R.name,
          children: [(0, V.jsxs)("table", {
            className: "dataTable progressBookTable progressBookExpanded",
            style: {
              minWidth: D.reduce((z, j) => z + j.width, 44) + 92 + (N ? 164 : 0) + (Le ? 520 : 0) + 56
            },
            children: [(0, V.jsxs)("colgroup", {
              children: [(0, V.jsx)("col", {
                style: {
                  width: 44
                }
              }), D.map(z => (0, V.jsx)("col", {
                style: {
                  width: z.width
                }
              }, z.index)), (0, V.jsx)("col", {
                style: {
                  width: 92
                }
              }), N && (0, V.jsxs)(V.Fragment, {
                children: [Le && (0, V.jsx)("col", {
                  style: {
                    width: 520
                  }
                }), (0, V.jsx)("col", {
                  style: {
                    width: 164
                  }
                })]
              }), (0, V.jsx)("col", {
                style: {
                  width: 56
                }
              })]
            }), (0, V.jsx)("thead", {
              children: (0, V.jsxs)("tr", {
                children: [(0, V.jsx)("th", {
                  children: N ? "重点" : "原表行号"
                }), D.map(z => (0, V.jsx)("th", {
                  className: z.width >= 500 ? "projectFeedbackWide" : void 0,
                  children: z.label
                }, z.index)), (0, V.jsx)("th", {
                  children: "跟进状态"
                }), N && (0, V.jsxs)(V.Fragment, {
                  children: [Le && (0, V.jsx)("th", {
                    children: "进度反馈"
                  }), (0, V.jsx)("th", {
                    children: "更新历史"
                  })]
                }), (0, V.jsx)("th", {
                  children: "查看"
                })]
              })
            }), (0, V.jsx)("tbody", {
              children: Xe.map((z, j) => (0, V.jsxs)("tr", {
                className: B.has(z.row) ? "completedRow" : void 0,
                children: [(0, V.jsx)("td", {
                  children: N ? (0, V.jsx)(hr, {
                    label: R.name + " · 第" + z.row + "行",
                    starred: se[z.row]?.starred,
                    onToggle: () => o({
                      sheet: R.name,
                      row: z.row,
                      field: "starred",
                      value: !se[z.row]?.starred,
                      version: r
                    })
                  }) : z.row
                }), D.map(K => {
                  let xe = _.get(K.index),
                    Pe = xe.get(z.row),
                    we = B.has(z.row),
                    Ne = Ha => xe.get(Ha) === Pe && B.has(Ha) === we;
                  if (j > 0 && Ne(Xe[j - 1].row)) return null;
                  let ke = 1;
                  for (; j + ke < Xe.length && Ne(Xe[j + ke].row);) ke++;
                  return (0, V.jsx)("td", {
                    rowSpan: ke,
                    className: [ke > 1 ? "progressMergedCell" : "", K.width >= 500 ? "projectFeedbackWide" : ""].filter(Boolean).join(" ") || void 0,
                    children: Nt(z, K, Pe)
                  }, K.index);
                }), (0, V.jsxs)("td", {
                  children: [Dt(z.row, "status"), (0, V.jsx)("div", {
                    className: "followupProgress",
                    children: Dt(z.row, "completion")
                  })]
                }), N && (0, V.jsxs)(V.Fragment, {
                  children: [Le && (0, V.jsx)("td", {
                    className: "projectFeedbackWide",
                    children: Dt(z.row, "feedback")
                  }), (0, V.jsx)("td", {
                    children: (0, V.jsx)(Xn, {
                      history: se[z.row]?.history
                    })
                  })]
                }), (0, V.jsx)("td", {
                  children: (0, V.jsx)("button", {
                    className: "btn small",
                    onClick: () => w(z.row),
                    children: "详情"
                  })
                })]
              }, z.row))
            })]
          }), !Xe.length && (0, V.jsx)("p", {
            className: "notice",
            children: "当前工作表暂无符合条件的记录。"
          })]
        }), m !== "weekly" && (0, V.jsxs)("div", {
          className: "tablefoot",
          children: ["显示 ", Xe.length, " 条 · 点击单元格编辑 · 合并单元格保存时同步更新同组记录"]
        }), fe && (0, V.jsx)("div", {
          className: "overlay centeredOverlay",
          onClick: () => w(null),
          children: (0, V.jsxs)("section", {
            className: "drawer largeDialog",
            role: "dialog",
            "aria-modal": "true",
            "aria-label": "项目进度详情",
            onClick: z => z.stopPropagation(),
            children: [(0, V.jsxs)("div", {
              className: "drawerhead",
              children: [(0, V.jsxs)("h2", {
                children: [R.name, t === 7 ? " · 第" + fe.row + "行" : " · 详情"]
              }), (0, V.jsx)("button", {
                className: "btn small",
                onClick: () => w(null),
                children: "关闭"
              })]
            }), (0, V.jsx)("dl", {
              className: "drawerbody progressBookDetail",
              children: [N && (0, V.jsxs)("div", {
                children: [(0, V.jsx)("dt", {
                  children: "瓶颈原因"
                }), (0, V.jsx)("dd", {
                  children: Dt(fe.row, "bottleneck")
                })]
              }), ...R.columns.map(z => (0, V.jsxs)("div", {
                children: [(0, V.jsx)("dt", {
                  children: z.label
                }), (0, V.jsx)("dd", {
                  children: Nt(fe, z, [fe.row])
                })]
              }, z.index))]
            })]
          })
        })]
      }, JSON.stringify([R.name, y, v, fe?.row]))]
    }), P]
  });
};
var Vu = e => JSON.parse(JSON.stringify(e));
function $2(e, t) {
  if (t === void 0) return [];
  if (!Array.isArray(t) || t.length > e.length || t.some(a => !a || typeof a != "object")) throw new Error("文字格式不正确");
  return zu(e, t);
};
var EngData = (() => {
  const nodeStates = ['待核实','未启动','进行中','已完成','取消'];
  const issueStates = ['已确认瓶颈','瓶颈待确认','待核实','跟进中','已关闭'];
  const issueRank = row => Math.min(2, issueStates.indexOf(row.state));
  const fields = {
    project: ['name','roles','target','targetName','progress','owner','focus','plan','impact'],
    nodes: ['title','planned','forecast','actual','state','note','owner','targetNode'],
    issues: ['nodeId','state','deadline','owner','step','problem','impact','action']
  };
  const isoFields = ['target','planned','forecast','actual','deadline'];
  const gap = (a,b) => a && b ? Math.round((Date.parse(a)-Date.parse(b))/86400000) : null;
  const doneText = name => name==='空压氮气改造'?'3月10日，年份待核实':'完成日期待核实';
  function validate(b) {
    if (!Array.isArray(b?.projects) || !b.projects.length || !b.date || iA(b.date)!==b.date ||
        !Number.isInteger(b.revision) || b.revision<0) throw Error('工程进度看板数据格式不正确');
    for(const list of [b.projects,...b.projects.flatMap(p=>[p.nodes,p.issues])]) {
      if(!Array.isArray(list)|| list.some(r=>!r || typeof r.id!=='string'||!/^[a-zA-Z0-9_-]+$/.test(r.id)) ||
         new Set(list.map(r=>r.id)).size!==list.length) throw Error('项目或明细标识无效');
    }
    for(const p of b.projects) {
      if(!p.name || !p.nodes.length || typeof p.targetLabel!=='string' || typeof p.source!=='string' || typeof p.short!=='string')
        throw Error('请核对工程项目名称及里程碑');
      for(const section of Object.keys(fields)) {
        for(const row of section==='project'?[p]:p[section]) {
          for(const k of fields[section]) {
            if(k==='targetNode'){
              if(typeof row[k]!=='boolean')throw Error('目标节点标记无效');
              continue;
            }
            if(typeof row[k] !=='string'||row[k].length>15000) throw Error('字段缺失或内容过长');
            if(isoFields.includes(k)&&row[k]&&iA(row[k])!==row[k]) throw Error('日期格式有误');
          }
          if(section==='nodes'&&(!nodeStates.includes(row.state)||!row.title))throw Error('请核对节点名称和状态');
          if(section==='issues'&&(!issueStates.includes(row.state)||!row.step || !p.nodes.some(n=>n.id===row.nodeId)))
            throw Error('请核对问题环节、状态与受影响节点');
        }
      }
    }
    return b;
  }
  function readBook(bytes){
    if(!bytes?.length || bytes.length>5242880)throw Error('请选择不超过 5 MB 的工程建设项目进度看板 .xlsx 文件');
    const book=mr(bytes);
    const overview=book.sheets.find(s=>s.name==='工程建设总览');
    if(!overview)throw Error('缺少「工程建设总览」，请使用工程进度看板模板。');
    const reader = sheet => {
      const mapped = new Map(sheet.rows.map(r=>[r.row,r.values]));
      return (col,row) => String(mapped.get(row)?.[Ga(col)-1]??'').trim();
    };
    function date(value) {
      if(!value)return '';
      if(/^\d+(\.\d+)?$/.test(value) && +value>20000 && +value<100000) {
        return new Date(Date.UTC(book.date1904?1904:1899,book.date1904?0:11,book.date1904?1:30)+Math.floor(+value)*86400000).toISOString().slice(0,10);
      }
      const parsed=iA(value);
      if(!parsed)throw Error('有无法识别的日期「'+value+'」，请在原表核对。');
      return parsed;
    }
    const overviewCell=reader(overview);
    const projects = [];
    for(const sheet of book.sheets) {
      if(sheet===overview)continue;
      const cell=reader(sheet);
      const issueHeader=sheet.rows.find(r=>cell('B',r.row)==='受影响节点')?.row;
      if(!issueHeader || cell('B',10)!=='关键节点' || !cell('B',2)) throw Error('「'+sheet.name+'」与项目详情模板不符');
      const id='p'+(projects.length+1);
      const endNodes=[19,20,21].map(n=>cell('P',n)).filter(Boolean);
      const nodes=[],issues=[];
      for(let i=11;i<issueHeader-1;i++){
        const title=cell('B',i);
        if(!title) continue;
        if(nodes.some(n=>n.title===title))throw Error(sheet.name+' 有重名里程碑，请先在工作簿核对');
        nodes.push({id:id+'n'+i,title,planned:date(cell('C',i)),forecast:date(cell('D',i)),
          actual:date(cell('E',i)),state:cell('F',i)||'待核实',note:cell('G',i),owner:cell('I',i),
          targetNode:endNodes.includes(title)});
      }
      if(!nodes.some(n=>n.targetNode)&&nodes.length)nodes.at(-1).targetNode=true;
      for (const {row:i} of sheet.rows) {
        if(i<=issueHeader||!cell('F',i))continue;
        const node=nodes.find(n=>n.title===cell('B',i));
        if(!node)throw Error(sheet.name+' 第'+i+'行的问题没有对应节点');
        issues.push({id:id+'i'+i,nodeId:node.id,state:cell('C',i)||'待核实',deadline:date(cell('D',i)),
          owner:cell('E',i),step:cell('F',i),problem:cell('G',i),impact:cell('H',i),action:cell('I',i)});
      }
      if(!nodes.length)throw Error('「'+sheet.name+'」未找到关键节点');
      projects.push({id,short:sheet.name,name:cell('B',2),roles:cell('C',3),source:cell('G',3),
        targetLabel:cell('B',5),target:date(cell('C',5)),targetName:cell('D',5),
        progress:cell('C',6),owner:cell('H',6),focus:cell('C',7),plan:cell('H',7),impact:cell('C',8),
        nodes,issues});
    }
    const order=new Map([5,14,22,30,38].flatMap(r=>['B','H'].map(c=>overviewCell(c,r))).map((x,i)=>[x,i]));
    projects.sort((a,b)=>(order.get(a.name)??99)-(order.get(b.name)??99));
    return validate({date:date(overviewCell('K',2))||Wc(),revision:0,projects});
  }
  function compute(p,date) {
    const active=p.nodes.filter(n=>n.state!=='取消');
    const done=active.filter(n=>n.state==='已完成').length;
    const complete=active.length>0&&done===active.length;
    const unfinished=active.filter(n=>n.state!=='已完成'&&n.planned).sort((a,b)=>a.planned.localeCompare(b.planned));
    const next=unfinished[0];
    const same=next?unfinished.filter(r=>r.planned===next.planned).length:0;
    const targets=active.filter(n=>n.targetNode);
    const dates=targets.map(n=>n.state==='已完成'?n.actual:n.forecast);
    const finish=dates.length&&dates.every(Boolean)?dates.sort().at(-1):'';
    const variance=gap(finish,p.target);
    const open=p.issues.filter(i=>i.state!=='已关闭').sort((a,b)=>issueRank(a)-issueRank(b));
    const top=open[0], confirmed=top?.state==='已确认瓶颈';
    const state=confirmed?'有瓶颈':!complete&&variance>0?'预计延期':top?'需协调':complete?'已完成':'跟进中';
    const group=state==='已完成'||state==='跟进中'?state:'需协调';
    const priority=['有瓶颈','预计延期','需协调','跟进中','已完成'].indexOf(state);
    let focus=p.focus;
    if(p.short==='十四车间'&&focus==='12月15日确认到期。VHP灭菌柜和传递窗待环境恢复，PMS待接入工业网络。'){
      const checks=[open.some(i=>i.step==='灭菌柜及传递窗')?'VHP灭菌柜和传递窗待环境恢复':'',
        open.some(i=>i.step==='PMS系统')?'PMS待接入工业网络':''].filter(Boolean);
      focus=checks.length?'12月15日确认到期。'+checks.join('，')+'。':'核实分项确认进度，确认年底前能否完成全部设备调试。';
    }
    return {p,active:active.length,done,complete,pct:active.length?Math.round(100*done/active.length):0,
      next,same,days:gap(next?.planned,date),finish,variance,open,top,state,group,priority,focus,
      actualText:finish||doneText(p.short),late:unfinished.filter(n=>n.planned<date).length,
      action:top?top.action:complete&&finish?'完工日期已确认':p.plan,
      owner:top?top.owner:p.owner,impact:top?top.impact:p.impact};
  }
  function view(board,date){
    return board.projects.map(p=>compute(p,date)).sort((a,b)=>a.priority-b.priority ||
      (a.days??Infinity)-(b.days??Infinity));
  }
  function matches(r,query){
    const term=query.trim().toLocaleLowerCase();
    if(!term)return true;
    const {p}=r;
    const content=[r.focus,r.state,r.group,p.short,...fields.project.map(k=>p[k]),
      ...p.nodes.flatMap(n=>fields.nodes.map(k=>n[k])),
      ...p.issues.flatMap(i=>fields.issues.filter(k=>k!=='nodeId').map(k=>i[k]))];
    return content.some(v=>typeof v==='string'&&v.toLocaleLowerCase().includes(term));
  }
  function commit(data,change){
    const previous=data.engineeringBoard;
    let board=Vu(previous);
    let title='工程进度看板',before='',after='';
    const {projectId,section,rowId,field,value,op}=change;
    if(op==='import'){
      if(change.revision!==previous.revision)throw Error('看板已更新，请重新选择文件。');
      board=validate(value);
      before=previous.date+' · '+previous.projects.length+'个项目';
      after=board.date+' · '+board.projects.length+'个项目';
    } else {
      const p=board.projects.find(x=>x.id===projectId);
      if(!p || !Object.hasOwn(fields,section))throw Error('项目或字段无效，请刷新看板');
      title+=' · '+p.name;
      if(op==='add'&&['nodes','issues'].includes(section)){
        const id=newEntryId();
        const added=section==='nodes'?{id,title:value.title?.trim(),planned:value.planned||'',forecast:'',actual:'',
          state:'待核实',note:'',owner:value.owner||'',targetNode:false}:
          {id,nodeId:value.nodeId,state:value.state,deadline:value.deadline||'',owner:value.owner?.trim()||'',
          step:value.step?.trim(),problem:value.problem?.trim()||'',impact:value.impact?.trim()||'',action:value.action?.trim()||''};
        p[section].push(added);after=added;
      } else if(op==='update' && fields[section].includes(field)){
        const current=section==='project'?p:p[section].find(row=>row.id===rowId);
        if(!current||current[field]!==change.oldValue)throw Error('该字段已更新，请重新打开看板后再改。');
        if(field==='targetNode'?typeof value!=='boolean':typeof value!=='string')throw Error('字段格式不正确');
        const label=section==='project'?p.name:section==='nodes'?current.title:current.step;
        title+=' · '+label;
        before={[field]:current[field]};current[field]=typeof value==='string'?value.trim():value;
        after={[field]:current[field]};
      } else throw Error('不支持此项修改');
    }
    board={...board,revision:previous.revision+1};
    validate(board);
    const entry={id:newEntryId(),record_id:title,actor:'本地编辑',created_at:new Date().toISOString(),
      before:JSON.stringify(before),after:JSON.stringify(after)};
    return {...data,engineeringBoard:board,logs:[entry,...(data.logs||[])].slice(0,200),meta:{...data.meta,revision:(data.meta.revision||0)+1}};
  }
  return {readBook,validate,compute,view,matches,commit,gap,nodeStates,issueStates};
})();
var EngineeringPage = (() => {
  const h=React.createElement, {useState,useRef,useLayoutEffect}=React;
  const paths={
    board:'M3 4h7v7H3z M14 4h7v7h-7z M3 15h7v5H3z M14 15h7v5h-7z',
    list:'M8 5h13 M8 12h13 M8 19h13 M3 5h.1 M3 12h.1 M3 19h.1',
    screen:'M3 4h18v13H3z M8 21h8 M12 17v4',
    close:'M6 6l12 12 M6 18L18 6',
    file:'M12 16V3 M7 8l5-5 5 5 M4 14v6h16v-6',
    find:'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0 M16 16l5 5',
    person:'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2q0-5 8-5t8 5v2',
    plan:'M4 5h16v16H4z M4 10h16 M8 3v4 M16 3v4 M8 15h3 M14 15h2',
    flag:'M5 22V3 M5 4q4-3 8 0t7 0v10q-3 3-7 0t-8 0',
    check:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6',
    clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 6v6l4 2',
    plus:'M12 5v14 M5 12h14',
    note:'M8 4H4v17h16V4h-4 M8 2h8v5H8z M8 12h8 M8 16h5',
    alert:'M12 3L2 21h20L12 3z M12 9v5 M12 17h.1'
  };
  const icon=(name,size=16)=>h('svg',{width:size,height:size,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:1.8,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:paths[name]}));
  const btn=(cls,cb,children,opts={})=>h('button',{type:'button',className:'enBtn '+cls,onClick:cb,...opts},children);
  const groupKey=state=>state==='已完成'||state==='已关闭'?'done':state==='跟进中'||state==='进行中'?'doing':state==='有瓶颈'||state==='已确认瓶颈'||state==='预计延期'?'danger':state==='需协调'||state==='瓶颈待确认'||state==='待核实'?'watch':'idle';
  const badge=state=>h('span',{className:'enTag '+groupKey(state)},state);
  const fieldLine=(title,value,more='',cls='')=>h('div',{className:'enLine '+cls},h('span',{className:'enKey'},title),h('div',{className:'enValue'},value||'待补充'),more||null);
  const dueLabel=(days)=>days==null?null:h('span',{className:'enDays '+(days<0?'danger':days<=7?'watch':'')},days<0?'超期 '+(-days)+' 天':days===0?'今天到期':'剩 '+days+' 天');
  const percent=r=>h('div',{className:'enProgress','aria-label':'已完成 '+r.done+' / '+r.active+' 个关键节点'},
    h('span',null,'节点完成 ',h('b',null,r.done+' / '+r.active)),h('div',null,h('i',{style:{width:r.pct+'%'}})));
  const dateInfo=r=>!r.finish?(r.complete?'完工日期待补':'预计日期待反馈'):r.variance==null?'目标日期待补':r.variance===0?'按期':(r.variance>0?'晚 ':'提前 ')+Math.abs(r.variance)+' 天';
  function focusOn(id) {
    requestAnimationFrame(()=>{
      const el=document.getElementById(id);
      if(!el)return;
      el.scrollIntoView({block:'start',behavior:'instant'});
      el.classList.remove('enFlash');
      requestAnimationFrame(()=>el.classList.add('enFlash'));
    });
  }

  function BoardCard({r,open,date}) {
    const {p,top,owner,next,focus,action,impact}=r;
    const type=groupKey(r.state);
    const node=top&&p.nodes.find(n=>n.id===top.nodeId);
    const nextLabel=!next?'节点日期待补':next.title+(r.same>1?'等 '+r.same+' 项':'');
    return h('article',{className:'enCard '+type,'aria-label':p.name,onClick:()=>open(p.id)},
      h('div',{className:'enCardTop'},h('h2',null,p.name),badge(r.state),
        btn('enDetailButton',e=>{e.stopPropagation();open(p.id)},'项目详情',{'aria-label':'查看'+p.name+'项目详情'})),
      h('div',{className:'enTarget'},h('div',null,h('span',{className:'enKey'},p.targetLabel||'项目目标'),
        h('b',null,p.target||'日期待补'),h('span',null,p.targetName)),percent(r)),
      h('div',{className:'enCardBody'},
        fieldLine('当前进展',p.progress),
        r.complete?fieldLine('实际完成',r.actualText):fieldLine('关键节点',h('span',null,next&&h('strong',null,next.planned+'  '),nextLabel),dueLabel(r.days)),
        !r.complete&&r.finish&&fieldLine('最新预计',r.finish,h('span',{className:'enDays '+(r.variance>0?'danger':'')},dateInfo(r))),
        !r.complete && focus && fieldLine(top?'近期核实':'关注事项',focus)),
      h('div',{className:'enBottom'},
        (!r.complete||top)&&h('div',{className:'enRiskBox'},
          top&&h('div',{className:'enProblemTitle'},
            icon(r.priority===0?'alert':'flag'),h('strong',null,top.step),h('span',null,top.state),
            btn('enIssueLink',e=>{e.stopPropagation();open(p.id,'eng-issues')},'未关闭 '+r.open.length+' 项',{'aria-label':p.name+'未关闭 '+r.open.length+' 项'})),
          top&&fieldLine('当前问题',top.problem),
          !top&&r.state==='预计延期'&&fieldLine('延期风险',dateInfo(r)+'，预计于 '+r.finish+' 完成。'),
          fieldLine('可能影响',impact||'影响待评估','','enEffect'),
          top&&node&&h('div',{className:'enRelates'},'关联节点 · '+node.title,top.deadline&&'　解决期限 '+top.deadline,top.deadline&&dueLabel(EngData.gap(top.deadline,date)))),
        h('div',{className:'enAction'},fieldLine(r.group==='需协调'?'需协调':r.complete?'归档核对':'下一步',action||'跟进安排待补',
          h('span',{className:'enOwner'},icon('person',15),owner||'待分配')))));
  }

  // 文本在单元格内增长，日期和选项使用原位控件。Esc 取消，失焦提交。
  function Cell({value='',label,save,type='text',options,placeholder='点击填写',className=''}) {
    const [editing,setEditing]=useState(false),[draft,setDraft]=useState(value),[error,setError]=useState('');
    const input=useRef(null),busy=useRef(false),cancel=useRef(false),lastValue=useRef(value);
    const size=el=>{if(el?.tagName==='TEXTAREA'){el.style.height='auto';el.style.height=Math.max(68,el.scrollHeight+6)+'px';}};
    useLayoutEffect(()=>{
      if(!editing||!input.current)return;
      input.current.focus();size(input.current);
      if(options){try{input.current.showPicker?.()}catch{}}
    },[editing]);
    async function commit(v=draft){
      if(cancel.current||busy.current)return;
      busy.current=true;
      try{
        if(v!==lastValue.current)await save(v,lastValue.current);
        setEditing(false);setError('');
      }catch(err){setError(err.message||'保存失败');}
      finally{busy.current=false;}
    }
    const common={ref:input,'aria-label':label,value:draft,className:'enInput',
      onBlur:()=>commit(),onChange:e=>{setDraft(e.target.value);size(e.target)},
      onKeyDown:e=>{
        if(e.nativeEvent.isComposing)return;
        if(e.key==='Escape'){e.stopPropagation();cancel.current=true;setEditing(false);setError('');}
        if(e.key==='Enter'&&(type!=='text'||e.ctrlKey||e.metaKey)){e.preventDefault();commit();}
      }};
    const display=options?options.find(o=>o[0]===value)?.[1]:value;
    if(!React.useContext(Access))return h('span',{className:'enStatic '+className},display||'—');
    if(!editing)return btn('enValueBtn '+className+(!value?' empty':'')+(options||type==='date'?' enPick':''),
      ()=>{lastValue.current=value;cancel.current=false;setDraft(value);setEditing(true);},
      display||placeholder,{'aria-label':'编辑'+label,title:'编辑'+label});
    return h('div',{className:'enInline'},options?h('select',{...common,onChange:e=>{setDraft(e.target.value);commit(e.target.value)}},
      options.map(([id,name])=>h('option',{key:id,value:id},name))):type==='date'?h('input',{...common,type:'date',min:'1900-01-01',max:'9999-12-31'}):h('textarea',{...common,rows:2,maxLength:15000}),
      error&&h('span',{role:'alert',className:'enError'},error,btn('',()=>{setEditing(false);setError('')},'取消')));
  }
  const optionsOf=arr=>arr.map(a=>[a,a]);
  function AddRecord({project:p,section,send,close}){
    const issue=section==='issues';
    const newInput=(key,label,opts=[],required=false)=>h('label',{key},label+(required?' *':''),
       opts.length?h('select',{name:key,required,defaultValue:opts[0][0]},opts.map(o=>h('option',{key:o[0],value:o[0]},o[1]))):
       ['planned','deadline'].includes(key)?h('input',{name:key,type:'date'}):
       ['problem','impact','action'].includes(key)?h('textarea',{rows:2,name:key,maxLength:15000,required}):
       h('input',{name:key,defaultValue:key==='owner'?p.owner:'',maxLength:200,required}));
    const [error,fail]=useState('');
    return h('form',{className:'enForm',onSubmit:async e=>{
      e.preventDefault();const value=Object.fromEntries(new FormData(e.currentTarget));
      try{await send({op:'add',projectId:p.id,section,value});close();}catch(e){fail(e.message);}
    }},h('div',{className:'enFormGrid'},issue?[
      newInput('nodeId','受影响节点',[['','选择节点'],...p.nodes.map(n=>[n.id,n.title])],true),
      newInput('step','具体环节',[],true),newInput('state','问题状态',optionsOf(['待核实','瓶颈待确认','已确认瓶颈','跟进中'])),
      newInput('deadline','解决期限'),newInput('owner','跟进人')]:[newInput('title','关键节点',[],true),newInput('planned','计划完成'),newInput('owner','节点责任人')]),
      issue&&h('div',{className:'enFormGrid enLong'},newInput('problem','当前问题',[],true),newInput('impact','可能后果'),newInput('action','下一步行动')),
      h('div',{className:'enBtns'},error&&h('span',{role:'alert',className:'enError'},error),btn('outline',close,'取消'),h('button',{type:'submit',className:'enBtn solid'},issue?'保存问题':'保存节点')));
  }
  function Details({r,records,open,send,date,back}) {
    const {p}=r;
    const [form,setForm]=useState(''),[showClosed,setShowClosed]=useState(false);
    const edit=(row,section,field,label,opts={})=>h(Cell,{key:field,label,value:row[field],
      save:(value,oldValue)=>send({op:'update',projectId:p.id,section,rowId:row.id,field,value,oldValue}),...opts});
    const projectCell=(field,label,opts)=>field==='focus'?h(Cell,{
      key:field,label,value:r.focus,
      save:value=>send({op:'update',projectId:p.id,section:'project',field,value,oldValue:p.focus})
    }):edit(p,'project',field,label,opts);
    const issueCell=(i,f,label,opts)=>edit(i,'issues',f,i.step+' · '+label,opts);
    const nodes=p.nodes, choices=nodes.map(n=>[n.id,n.title]);
    const closed=p.issues.filter(i=>i.state==='已关闭');
    const visibleIssues=showClosed?[...r.open,...closed]:r.open;
    const editable=React.useContext(Access);
    const add=(key,label)=>editable&&btn('outline',()=>setForm(form===key?'':key),h(React.Fragment,null,icon('plus'),label));
    const addForm=key=>form===key&&h(AddRecord,{key,project:p,section:key,send,close:()=>setForm('')});
    const md=(title,body)=>h('div',null,h('span',{className:'enMetaLabel'},title),body);
    const nodeRow=(n)=>{
      const related=r.open.filter(i=>i.nodeId===n.id);
      const cell=(f,label,opts={})=>edit(n,'nodes',f,n.title+' · '+label,opts);
      const days=n.planned&&n.state!=='已完成'&&n.state!=='取消'?EngData.gap(n.planned,date):null;
      const td=(title,...rest)=>h('td',{'data-label':title},...rest);
      return h('tr',{key:n.id,id:'eng-node-'+n.id,className:n.state==='已完成'?'enComplete':n.state==='取消'?'enCancel':''},
        td('关键节点',cell('title','关键节点',{className:'enBold'}),n.targetNode&&h('small',{className:'enTargetNote'},'目标节点')),
        td('计划完成',cell('planned','计划完成',{type:'date',placeholder:'日期待补'}),days!==null&&days<=7&&dueLabel(days)),
        td('最新预计',cell('forecast','最新预计',{type:'date',placeholder:'待反馈'})),
        td('实际完成',cell('actual','实际完成',{type:'date',placeholder:n.state==='已完成'?'日期待补':'未填写'})),
        td('节点状态',cell('state','节点状态',{options:optionsOf(EngData.nodeStates),className:'enStatus '+groupKey(n.state)})),
        td('进展与前置条件',cell('note','进展与前置条件')),
        td('关联问题',related.length?related.map(i=>btn('enLink',()=>focusOn('eng-issue-'+i.id),i.step,{key:i.id})):'—'),
        td('节点责任人',cell('owner','节点责任人',{placeholder:'待分配'})));
    };
    function issueRow(i) {
      const node=nodes.find(n=>n.id===i.nodeId);
      return h('article',{key:i.id,className:'enIssue '+groupKey(i.state),id:'eng-issue-'+i.id},
        h('div',{className:'enIssueTop'},
          h('div',{className:'enIssueName'},issueCell(i,'step','具体环节',{className:'enBold'}),issueCell(i,'state','问题状态',{options:optionsOf(EngData.issueStates),className:'enStatus '+groupKey(i.state)})),
          md('受影响节点',h('div',{className:'enNodeRef'},issueCell(i,'nodeId','受影响节点',{options:choices}),btn('enLink',()=>focusOn('eng-node-'+node.id),'定位'))),
          md('跟进人',issueCell(i,'owner','跟进人',{placeholder:'待分配'})),
          md('解决期限',h('div',{className:'enNodeRef'},issueCell(i,'deadline','解决期限',{type:'date',placeholder:'待确认'}),
            i.state!=='已关闭'&&i.deadline&&dueLabel(EngData.gap(i.deadline,date))))),
        h('div',{className:'enIssueText'},md('当前问题',issueCell(i,'problem','当前问题')),md('可能后果',issueCell(i,'impact','可能后果')),md('下一步行动',issueCell(i,'action','下一步行动'))));
    }
    const issuePanel=h('section',{className:'enPanel',id:'eng-issues'},
      h('div',{className:'enSectionTitle'},h('h3',null,'问题与协调事项'),h('span',{className:'enCount'},'未关闭 '+r.open.length+' 项'),
        !!closed.length&&btn('enLink',()=>setShowClosed(!showClosed),showClosed?'收起已关闭':'已关闭 '+closed.length+' 项'),add('issues','新增问题')),
      addForm('issues'),visibleIssues.length?visibleIssues.map(issueRow):h('p',{className:'enQuiet'},'暂无未关闭问题'));
    const milePanel=h('section',{className:'enPanel',id:'eng-nodes'},
      h('div',{className:'enSectionTitle'},h('h3',null,'关键里程碑'),h('span',{className:'enCount'},'已完成 '+r.done+' / '+r.active+' 项'),add('nodes','新增节点')),
      addForm('nodes'),
      h('div',{className:'enTableWrap'},h('table',{className:'enTable'},
        h('colgroup',null,[15,11,11,11,10,21,12,9].map((w,k)=>h('col',{key:k,style:{width:w+'%'}}))),
        h('thead',null,h('tr',null,['关键节点','计划完成','最新预计','实际完成','节点状态','进展与前置条件','关联问题','节点责任人'].map(v=>h('th',{key:v,scope:'col'},v)))),
        h('tbody',null,nodes.map(nodeRow)))));
    return h('div',{className:'enDetails'},
      h('div',{className:'enDetailTop'},btn('solid enBack',back,h(React.Fragment,null,icon('board',18),'返回工程进度看板')),
        h('select',{'aria-label':'切换工程项目',value:p.id,onChange:e=>open(e.target.value)},records.map(v=>h('option',{key:v.p.id,value:v.p.id},v.p.name))),
        h('div',{className:'enBtns'},btn('outline',()=>focusOn('eng-nodes'),'关键里程碑 '+r.done+'/'+r.active),btn('outline',()=>focusOn('eng-issues'),'问题与协调 '+r.open.length))),
      h('section',{className:'enPanel enProjectHead'},
        h('div',{className:'enTitleLine'},h('h2',null,p.name),badge(r.state),h('span',{className:'enHint'},'点击字段原地编辑，移开焦点保存')), 
        h('div',{className:'enRoles'},projectCell('roles','项目分工')),
        h('div',{className:'enDetailFacts'},
          md(p.targetLabel,projectCell('targetName','目标内容')),
          md('项目目标日期',projectCell('target','项目目标日期',{type:'date',placeholder:'日期待补'})),
          md(r.complete?'实际完成日':'预计完成日',h('div',{className:'enComputed'},r.finish||'待补充',r.finish&&h('small',null,dateInfo(r)))),
          md('日常跟进人',projectCell('owner','日常跟进人'))),
        h('div',{className:'enSummaryText'},md('当前进展',projectCell('progress','当前进展')),md(r.complete?'归档核对':'本周关注',projectCell('focus','本周关注')),
          (!r.complete||p.impact)&&md('对后续的影响',projectCell('impact','对后续的影响')),md('跟进安排',projectCell('plan','跟进安排')))),
      r.open.length?issuePanel:milePanel,r.open.length?milePanel:issuePanel,
      h('div',{className:'enDetailFoot'},h('small',null,p.source),btn('outline',back,'返回工程进度看板')));
  }
  function Page(props){
    const {engineeringBoard:board,sendBoard:send}=props;
    const [date,changeDate]=useState(board.date);
    const [tab,choose]=useState('board'),[selected,select]=useState(''),[key,setKey]=useState('全部项目'),[query,setQuery]=useState('');
    const [presentation,display]=useState(false),[candidate,preview]=useState(null),[error,fail]=useState('');
    const lastY=useRef(0),file=useRef(null),backTo=useRef('');
    const records=EngData.view(board,date);
    const current=records.find(r=>r.p.id===selected);
    const groups=[['全部项目','board','idle'],['需协调','flag','watch'],['跟进中','clock','doing'],['已完成','check','done']];
    const counts=label=>label==='全部项目'?records.length:records.filter(r=>r.group===label).length;
    const matches=records.filter(r=>(key==='全部项目'||r.group===key) && EngData.matches(r,query));
    useLayoutEffect(()=>{
      if(!presentation)return;
      document.body.classList.add('enPresent');
      const leave=e=>{if(e.key==='Escape')display(false)};
      window.addEventListener('keydown',leave);
      return ()=>{document.body.classList.remove('enPresent');window.removeEventListener('keydown',leave)};
    },[presentation]);
    useLayoutEffect(()=>{if(!current&&tab==='board'&&lastY.current){window.scrollTo(0,lastY.current);lastY.current=0}},[selected,tab]);
    function open(id,anchor){
      if(!selected)lastY.current=window.scrollY;
      preview(null);fail('');select(id);
      if(anchor)focusOn(anchor);else window.scrollTo(0,0);
    }
    function back(){
      if(current&&key!=='全部项目'&&key!==current.group)setKey('全部项目');
      if(current&&query&&!EngData.matches(current,query))setQuery('');
      select('');window.scrollTo(0,0);
    }
    function switchTab(k){
      if(k===tab&&selected){back();return}
      if(k===tab)return;
      if(tab==='board'){backTo.current=selected;lastY.current=window.scrollY;}
      choose(k);fail('');preview(null);window.scrollTo(0,0);
      if(k==='board'&&backTo.current)select(backTo.current);
    }
    async function importFile(evt){
      const raw=evt.target.files[0];evt.target.value='';if(!raw)return;
      fail('');preview(null);
      try{
        if(raw.size>5242880)throw Error('文件应小于 5 MB。');
        const next=EngData.readBook(new Uint8Array(await raw.arrayBuffer()));
        preview({name:raw.name,next,revision:board.revision});
      }catch(e){fail(e.message||'请检查表格格式');}
    }
    async function confirmImport(){
      try{
        await send({op:'import',value:candidate.next,revision:candidate.revision});
        changeDate(candidate.next.date);preview(null);fail('');setKey('全部项目');setQuery('');select('');
      }catch(err){fail(err.message);}
    }
    return h('section',{className:'enWorkspace','aria-label':'工程建设项目'},
      h('div',{className:'enHeading'},
        h('h1',null,'工程建设项目'),
        h('div',{className:'enTabs'},[['board','进度看板','board'],['plans','详细计划','list']].map(([k,label,sym])=>
          btn('enTab',()=>switchTab(k),h(React.Fragment,null,icon(sym),label),{key:k,'aria-pressed':tab===k}))),
        h('div',{className:'enTopTools'},
          h('label',{className:'enBaseDate'},tab==='board'?'周会基准日':'统计截止日',h('input',{type:'date',value:tab==='board'?date:props.asOf,onChange:e=>tab==='board'?changeDate(e.target.value||board.date):props.changeDate(e.target.value||Wc()),'aria-label':tab==='board'?'周会基准日':'统计截止日'})),
          props.editable&&tab==='board'&&!current&&!presentation&&btn('outline enImportButton',()=>file.current.click(),h(React.Fragment,null,icon('file'),'导入看板')),
          btn(presentation?'outline':'solid',()=>{display(!presentation);window.scrollTo(0,0)},h(React.Fragment,null,icon(presentation?'close':'screen'),presentation?'退出展示':'周会展示'),{'aria-pressed':presentation}))),
      tab==='plans'?h(wp,props):current?h(Details,{key:current.p.id,r:current,records,open,send,date,back}):
      h(React.Fragment,null,
        h('input',{type:'file',hidden:true,accept:'.xlsx',ref:file,onChange:importFile,'aria-label':'选择 Excel 看板'}),
        (error||candidate)&&h('section',{className:'enImportConfirm'},error&&h('div',{role:'alert',className:'enError'},error),
          candidate&&h(React.Fragment,null,h('b',null,candidate.name+' · '+candidate.next.projects.length+' 个项目 · '+candidate.next.date),
          h('p',null,'确认后将替换进度看板中的项目、节点和协调事项。详细计划及其他板块保持不变。')),
          h('div',{className:'enBtns'},btn('outline',()=>{preview(null);fail('')},'取消'),candidate&&btn('solid',confirmImport,'确认替换看板'))),
        h('div',{className:'enToolbar'},
          h('div',{className:'enFilters'},groups.map(([label,sym,tone])=>btn('enFilter '+tone,()=>setKey(label),
            h(React.Fragment,null,icon(sym,17),label,h('b',null,counts(label))),{key:label,'aria-pressed':label===key}))),
          h('label',{className:'enSearch'},icon('find',18),h('input',{value:query,type:'search',placeholder:'搜索项目、跟进人或问题','aria-label':'搜索项目、跟进人或问题',onChange:e=>setQuery(e.target.value)}))),
        matches.length?h('div',{className:'enGrid'},matches.map(r=>h(BoardCard,{key:r.p.id,r,open,date}))):
          h('div',{className:'enEmpty'},'没有符合当前条件的项目',btn('outline',()=>{setKey('全部项目');setQuery('')},'查看全部项目')),
        h('footer',{className:'enFoot'},h('span',null,'看板底表日期 '+board.date+'　·　显示 '+matches.length+' / '+records.length+' 个项目'),
          h('span',null,'进度按关键节点统计，详细计划保留原始工作表。'))));
  }
  return Page;
})();
export function applyChange(l,e,t){let result;const ya=v=>{result=v};function apply(){
  if (e === "replace-progress-book") {
    
    let {
      number: n,
      source: r
    } = t;
    if (![7, 8].includes(n) || typeof r?.name != "string" || typeof r?.base64 != "string" || r.base64.length > 7e6) throw new Error("底单格式不正确");
    return xr(Ba(r.base64), n), ya({
      ...l,
      ...(n === 8 ? {
        phase3Followup: {}
      } : {
        engineeringFollowup: {}
      }),
      progressBooks: {
        ...l.progressBooks,
        [n]: r
      },
      progressEdits: {
        ...l.progressEdits,
        [n]: {}
      },
      progressVersions: {
        ...l.progressVersions,
        [n]: (l.progressVersions?.[n] || 0) + 1
      },
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    }), {
      ok: !0
    };
  }
  if (e === "edit-engineering-board") {

    const next = EngData.commit(l,t);
    ya(next);
    return {ok:true,revision:next.engineeringBoard.revision};
  }
  if (e === "save-building-report") {
    
    const {
      sheet,
      field,
      week,
      value
    } = t || {};
    const book = l.progressBooks?.[8];
    if (!xr(Ba(book.base64), 8, l.progressEdits?.[8]).some(item => item.name === sheet)) throw new Error("未找到对应项目");
    const reports = l.buildingReports || {};
    const current = Object.hasOwn(reports, sheet) ? reports[sheet] : {};
    let next;
    if (field === "finish") {
      if (typeof value !== "string" || value && iA(value) !== value) throw new Error("请选择有效的项目总完成时间");
      next = {
        ...current,
        finish: value
      };
    } else {
      if (!["progress", "decision"].includes(field) || !week || iA(week) !== week || buildingWeek(week) !== week || typeof value !== "string" || value.length > 15000) throw new Error("周会内容无效或过长");
      next = {
        ...current,
        weekly: {
          ...current.weekly,
          [week]: {
            ...current.weekly?.[week],
            [field]: value.trim()
          }
        }
      };
    }
    ya({
      ...l,
      buildingReports: {
        ...reports,
        [sheet]: next
      },
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    });
    return {
      ok: true
    };
  }
  if (e === "edit-book-followup") {
    
    let {
      number: n,
      sheet: r,
      row: u,
      field: A,
      value: o,
      version: d,
      styles: f
    } = t;
    if (n !== 8 && (n !== 7 || !["status", "completion"].includes(A))) throw new Error("项目跟进内容无效");
    let p = n === 8 ? "phase3Followup" : "engineeringFollowup";
    if (d !== (l.progressVersions?.[n] || 0)) throw new Error("记录已更新，请重新打开后编辑");
    let c = l.progressBooks?.[n];
    if (!xr(Ba(c.base64), n, l.progressEdits?.[n]).find(v => v.name === r)?.records.some(v => v.row === u)) throw new Error("未找到对应事项");
    let x = l[p] || {},
      y = x[r]?.[u] || {},
      L = {
        ...y
      };
    if (n === 8 && A === "bottleneck" && typeof o === "string" && o.length <= 15000) L.bottleneck = o.trim();else if (A === "starred" && typeof o == "boolean") L.starred = o;else if (A === "status" && pA.some(v => v === o)) L.status = o;else if (A === "completion" && (o === null || typeof o == "number" && Number.isFinite(o) && o >= 0 && o <= 100)) L.completion = o;else if (A === "feedback" && typeof o == "string" && o.length <= 15e3) {
      let v = $2(o, f);
      L.feedback = o, L.styles = {
        ...y.styles,
        feedback: v
      }, L.history = Cu(y.history, new Date().toISOString(), {
        text: y.feedback || "",
        styles: y.styles?.feedback || []
      }, {
        text: o,
        styles: v
      }, "进度反馈");
    } else throw new Error("项目跟进内容无效");
    return ya({
      ...l,
      [p]: {
        ...x,
        [r]: {
          ...x[r],
          [u]: L
        }
      },
      progressVersions: {
        ...l.progressVersions,
        [n]: d + 1
      },
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    }), {
      ok: !0
    };
  }
  if (e === "edit-progress-cells") {
    
    let {
      number: n,
      sheet: r,
      rows: u,
      column: A,
      value: o,
      version: d,
      styles: f
    } = t;
    if (n !== 7 && n !== 8) throw new Error("项目类型不正确");
    if (d !== (l.progressVersions?.[n] || 0)) throw new Error("底单已更新，请取消编辑后刷新重试");
    if (typeof o != "string" || o.length > 15e3) throw new Error("内容超过 15000 字");
    let p = l.progressBooks?.[n],
      c = l.progressEdits?.[n] || {},
      m = xr(Ba(p.base64), n, c).find(k => k.name === r),
      x = m?.columns.find(k => k.index === A)?.label;
    if (!m || !x || !Array.isArray(u) || !u.length || u.some(k => !m.records.some(E => E.row === k))) throw new Error("没有找到对应单元格");
    let y = {
        ...c[r]
      },
      L = Object.fromEntries(u.map(k => [k, m.records.find(E => E.row === k)?.values[A] || ""]));
    if (u.some(k => L[k] !== o)) for (let k of u) J2(m, y, k, A, o);
    let v = new Date().toISOString(),
      h = l.phase3Followup || {},
      S = {
        ...h[r]
      };
    if (n === 8) {
      let k = $2(o, f);
      for (let E of u) {
        let b = S[E] || {},
          I = b.styles?.[A] || [],
          O = OA(x) ? Cu(b.history, v, {
            text: L[E],
            styles: I
          }, {
            text: o,
            styles: k
          }, x) : b.history;
        S[E] = {
          ...b,
          styles: {
            ...b.styles,
            [A]: k
          },
          history: O
        };
      }
    }
    let w = {
      id: newEntryId(),
      record_id: r + " · " + x,
      actor: "本地编辑",
      created_at: v,
      before: JSON.stringify(L),
      after: JSON.stringify(Object.fromEntries(u.map(k => [k, o])))
    };
    return ya({
      ...l,
      ...(n === 8 ? {
        phase3Followup: {
          ...h,
          [r]: S
        }
      } : {}),
      progressEdits: {
        ...l.progressEdits,
        [n]: {
          ...c,
          [r]: y
        }
      },
      progressVersions: {
        ...l.progressVersions,
        [n]: d + 1
      },
      logs: [w, ...(l.logs || [])].slice(0, 200),
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    }), {
      ok: !0
    };
  }

}apply();return result;}
export { EngineeringPage,Access,EngData };