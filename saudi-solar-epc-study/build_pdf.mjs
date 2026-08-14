#!/usr/bin/env node
/**
 * يولّد النسخة المطبوعة من الدراسة: index.html ← دراسة-الطاقة-الشمسية-مقاولات-وصيانة.pdf
 *
 *   node build_pdf.mjs
 *
 * يتطلب Playwright ومتصفح Chromium. مسار المتصفح يُقرأ من PW_CHROMIUM
 * إن وُجد، وإلا يُستخدم المتصفح المثبّت مع Playwright.
 */

import { chromium } from 'playwright';
import { fileURLToPath } from 'url';
import path from 'path';
import fs from 'fs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SOURCE = path.join(HERE, 'index.html');
const TARGET = path.join(HERE, 'دراسة-الطاقة-الشمسية-مقاولات-وصيانة.pdf');

if (!fs.existsSync(SOURCE)) {
  console.error(`لم يُعثر على ${path.basename(SOURCE)}`);
  process.exit(1);
}

const launchOptions = process.env.PW_CHROMIUM
  ? { executablePath: process.env.PW_CHROMIUM }
  : {};

const browser = await chromium.launch(launchOptions);
const context = await browser.newContext({
  colorScheme: 'light',          // اللوحة الفاتحة حتى لو كان النظام داكناً
  viewport: { width: 794, height: 1123 },   // A4 بدقة 96 نقطة/بوصة
  // مطابقته لـ@page ضرورية: عدم تطابقهما يجعل التخطيط أعرض من مساحة
  // الرسم فيفيض النص خارج الصفحة ويُقصّ
});
const page = await context.newPage();

const errors = [];
page.on('pageerror', e => errors.push(String(e)));

await page.goto('file://' + SOURCE, { waitUntil: 'load' });
await page.emulateMedia({ media: 'print', colorScheme: 'light' });

await page.waitForTimeout(600);

await page.pdf({
  path: TARGET,
  printBackground: true,
  // @page في الأنماط هي المصدر الوحيد للحجم والهوامش. تمرير margin هنا
  // أيضاً يجعل كروم يجمع الاثنين فتخرج الهوامش غير متماثلة.
  preferCSSPageSize: true,
  displayHeaderFooter: true,
  headerTemplate: '<div></div>',
  footerTemplate: `
    <div style="width:100%;font-family:Tahoma,sans-serif;font-size:7pt;color:#6B7880;
                padding:0 15mm;display:flex;justify-content:space-between;direction:rtl">
      <span>مذكرة استثمارية · الطاقة الشمسية الموزّعة · أغسطس 2026</span>
      <span class="pageNumber"></span>
    </div>`,
});

await browser.close();

const kb = (fs.statSync(TARGET).size / 1024).toFixed(0);
console.log(`${path.basename(TARGET)} — ${kb} كيلوبايت`);
if (errors.length) console.error('أخطاء أثناء التحميل:', errors);
