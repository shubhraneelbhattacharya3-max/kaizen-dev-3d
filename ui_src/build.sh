# Rebuild reactor.js after editing reactor.tsx (needs Node; not needed to run KAIZEN)
npm install react@18.3.1 react-dom@18.3.1 three@0.169.0 @react-three/fiber@8.17.10 \
  @react-three/postprocessing@2.16.3 postprocessing@6.36.4 esbuild@0.24.0
npx esbuild reactor.tsx --bundle --minify --format=iife --target=es2020 \
  --define:process.env.NODE_ENV='"production"' --legal-comments=eof --outfile=../reactor.js
