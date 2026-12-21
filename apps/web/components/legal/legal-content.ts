export type LegalSection = {
  id: string;
  name: string;
  body: string[];
  list?: string[];
};

export type LegalDocument = {
  slug: string;
  name: string;
  updated: string;
  summary: string;
  sections: LegalSection[];
};

export const BRAND_NAME = "Taskika";

export const BACK_TO_SIGN_IN_LABEL = "Back to sign in";

export const TERMS_OF_SERVICE: LegalDocument = {
  slug: "terms",
  name: "Terms of Service",
  updated: "Last updated: December 21, 2026",
  summary:
    "These Terms of Service govern your access to and use of Taskika, including the Taskika web application, related services, and any workspaces you create or join. Please read them carefully.",
  sections: [
    {
      id: "acceptance",
      name: "1. Acceptance of these Terms",
      body: [
        "By accessing or using Taskika, you confirm that you have read, understood, and agree to be bound by these Terms of Service. If you do not agree to these Terms, you must not access or use the service.",
        'If you use Taskika on behalf of an organisation, you represent that you have the authority to bind that organisation to these Terms, and "you" refers to both you and that organisation.',
      ],
    },
    {
      id: "service",
      name: "2. The Service",
      body: [
        "Taskika is a work management platform that helps teams organise projects, work items, cycles, modules, pages, and related collaboration activities. You may use the service through the web application and any other interface we make available.",
        "We may add, change, improve, or retire features from time to time. We will take reasonable steps to avoid material disruption to active workspaces.",
      ],
    },
    {
      id: "accounts",
      name: "3. Eligibility and account security",
      body: [
        "You must be legally capable of entering into a binding agreement in your jurisdiction to use Taskika. If you are below the age of majority, you may use the service only with the involvement and consent of a parent or legal guardian.",
        "You agree to provide accurate account information, keep your login credentials confidential, and notify your workspace administrator or Taskika promptly if you suspect unauthorised access. You are responsible for activity carried out through your account.",
      ],
    },
    {
      id: "workspaces",
      name: "4. Workspaces and collaborators",
      body: [
        "A Taskika workspace is a shared space controlled by its administrators and members. Workspace administrators are responsible for deciding who may join, what roles and permissions members receive, and how workspace content is managed.",
        "Organisations that operate workspaces are responsible for obtaining any notices or consents required from their members before inviting them to a workspace.",
      ],
    },
    {
      id: "content",
      name: "5. Your content",
      body: [
        "You retain all ownership and intellectual property rights in the content you create, upload, or store in Taskika, including work items, comments, pages, files, attachments, and workspace settings.",
        "You grant Taskika a limited, non-exclusive, worldwide, royalty-free licence to host, store, copy, process, transmit, display, and create backups of your content solely as necessary to provide, secure, and support the service, and to comply with applicable law.",
        "You are responsible for ensuring that you have the rights required to submit your content to Taskika and that your content does not infringe the rights of others or violate applicable law.",
      ],
    },
    {
      id: "acceptable-use",
      name: "6. Acceptable use",
      body: ["You agree to use Taskika responsibly and lawfully. When using the service, you must not:"],
      list: [
        "violate any applicable law, regulation, or third-party right;",
        "upload or share content that is unlawful, harmful, harassing, defamatory, or infringing;",
        "introduce malware, viruses, or any code designed to disrupt or damage the service;",
        "attempt to gain unauthorised access to Taskika, other workspaces, accounts, or systems;",
        "interfere with or disrupt the integrity or performance of the service;",
        "send spam, scrape data belonging to others, or misuse another person's workspace;",
        "reverse engineer, resell, or sublicense the service except as expressly permitted by law or by written agreement with Taskika; or",
        "use automated means to access the service in a manner that imposes an unreasonable load on our infrastructure.",
      ],
    },
    {
      id: "third-party",
      name: "7. Third-party services and integrations",
      body: [
        "Taskika may allow you to connect third-party tools or services. Your use of a third-party service is governed by that provider's own terms and privacy practices. We are not responsible for third-party services and do not endorse them.",
      ],
    },
    {
      id: "fees",
      name: "8. Fees and paid features",
      body: [
        "Certain features or services may be offered for a fee. Any applicable fees, billing terms, and renewal conditions will be presented to you before you purchase them.",
        "Unless required by applicable law or expressly stated at the time of purchase, fees are non-refundable. You are responsible for any taxes that apply to your purchase.",
      ],
    },
    {
      id: "availability",
      name: "9. Availability, changes, and termination",
      body: [
        "We work to keep Taskika available and reliable, but we do not guarantee that the service will be uninterrupted, error-free, or available at all times. Scheduled maintenance, security incidents, and events outside our reasonable control may affect availability.",
        "We may suspend or terminate access to Taskika if you materially breach these Terms, if required by law, or if we reasonably believe your use creates risk for Taskika or other users. You may stop using the service at any time.",
        "If a workspace is terminated or deleted, content may be removed in accordance with our Privacy Policy and any backup procedures.",
      ],
    },
    {
      id: "intellectual-property",
      name: "10. Taskika intellectual property",
      body: [
        "Taskika and its licensors own the service, including its software, design, logos, text, graphics, and documentation, and all related intellectual property rights. Subject to these Terms, we grant you a limited, revocable, non-transferable right to access and use Taskika for your internal purposes.",
        "If you send us suggestions or feedback, you grant us the right to use it without restriction or obligation to you.",
      ],
    },
    {
      id: "disclaimers",
      name: "11. Disclaimers",
      body: [
        'To the fullest extent permitted by applicable law, Taskika is provided on an "as is" and "as available" basis, without warranties of any kind, whether express or implied, including implied warranties of merchantability, fitness for a particular purpose, title, and non-infringement.',
        "We do not warrant that the service will meet your specific requirements, that content will be accurate or complete, or that the service will be free of harmful components.",
      ],
    },
    {
      id: "liability",
      name: "12. Limitation of liability",
      body: [
        "To the fullest extent permitted by applicable law, Taskika will not be liable for any indirect, incidental, special, consequential, or punitive damages, or for any loss of profits, revenue, data, goodwill, or business opportunity, arising out of or in connection with your use of the service.",
        "Our total aggregate liability for any claim arising out of or relating to these Terms or the service will not exceed the amount you paid to Taskika for the service in the twelve (12) months before the event giving rise to the claim, or, where the service was provided free of charge, no monetary amount.",
      ],
    },
    {
      id: "indemnity",
      name: "13. Indemnification",
      body: [
        "You agree to indemnify and hold harmless Taskika and its officers, employees, and agents from any claims, liabilities, damages, losses, and expenses, including reasonable legal fees, arising out of your content, your use of the service, or your breach of these Terms or applicable law.",
      ],
    },
    {
      id: "governing-law",
      name: "14. Governing law and disputes",
      body: [
        "These Terms are governed by the laws of the United Republic of Tanzania, without regard to its conflict-of-law principles. Before starting formal proceedings, we encourage you to contact us so we can try to resolve the issue informally.",
        "Subject to any mandatory rights available to you under applicable law, the courts located in Tanzania will have jurisdiction over disputes arising out of or relating to these Terms or the service.",
      ],
    },
    {
      id: "changes",
      name: "15. Changes to these Terms",
      body: [
        'We may update these Terms from time to time. When we do, we will revise the "Last updated" date at the top of this page. For material changes, we will take reasonable steps to notify workspace administrators through the service or by email before the changes take effect.',
        "By continuing to use Taskika after updated Terms become effective, you agree to be bound by the revised Terms.",
      ],
    },
    {
      id: "contact",
      name: "16. Contact us",
      body: [
        "If you have questions about these Terms or the service, please contact us at support@taskika.vims.space.",
      ],
    },
  ],
};

export const PRIVACY_POLICY: LegalDocument = {
  slug: "privacy",
  name: "Privacy Policy",
  updated: "Last updated: December 21, 2026",
  summary:
    "This Privacy Policy explains how Taskika collects, uses, shares, and protects personal information when you use the Taskika web application and related services at taskika.vims.space.",
  sections: [
    {
      id: "overview",
      name: "1. Overview",
      body: [
        'Taskika ("Taskika", "we", "us", or "our") operates the Taskika work management service available at taskika.vims.space. We respect your privacy and are committed to handling personal information transparently and securely.',
        "This Privacy Policy applies to information we process when you visit or use Taskika, create or join a workspace, or communicate with us. It does not apply to third-party websites or services that you access through integrations.",
      ],
    },
    {
      id: "information-we-collect",
      name: "2. Information we collect",
      body: ["We collect information in the following categories:"],
      list: [
        "Account information: your name, email address, password (stored in hashed form), profile photo, language, and account preferences.",
        "Workspace content: projects, work items, comments, pages, cycles, modules, attachments, files, and settings you or your collaborators submit to a workspace.",
        "Usage and technical information: IP address, browser and device type, operating system, log data, timestamps, pages viewed, and actions taken within the service.",
        "Cookies and local storage: session identifiers, security tokens, and preference settings stored in your browser.",
        "Communications: information you provide when you contact support or send us feedback.",
      ],
    },
    {
      id: "how-we-use",
      name: "3. How we use information",
      body: ["We use the information we collect to:"],
      list: [
        "provide, operate, maintain, and secure the Taskika service;",
        "authenticate users and manage workspace access and permissions;",
        "enable collaboration, notifications, and workspace features;",
        "detect, prevent, and investigate fraud, abuse, and security incidents;",
        "provide customer support and respond to your requests;",
        "understand how the service is used so we can improve features and performance;",
        "comply with legal obligations and enforce our Terms of Service; and",
        "send service-related messages, such as security alerts and important updates.",
      ],
    },
    {
      id: "legal-bases",
      name: "4. Legal bases for processing",
      body: [
        "Where applicable law requires a legal basis, we process personal information: (a) as necessary to perform our contract with you, including providing the service; (b) based on our legitimate interests in operating, securing, and improving Taskika; (c) with your consent, where we ask for it; and (d) as necessary to comply with legal obligations.",
      ],
    },
    {
      id: "sharing",
      name: "5. How we share information",
      body: ["We do not sell your personal information. We may share information in the following circumstances:"],
      list: [
        "Within your workspace: your profile and content are visible to workspace members according to the permissions and roles configured by workspace administrators.",
        "Service providers: trusted providers that help us host, store, secure, email, and support the service, bound by confidentiality and data protection obligations.",
        "Integrations: when you or a workspace administrator enable a third-party integration, information may be shared with that provider as needed for the integration to work.",
        "Legal and safety: when required by law, legal process, or to protect the rights, property, or safety of Taskika, our users, or the public.",
        "Business transfers: in connection with a merger, acquisition, financing, or sale of assets, subject to appropriate confidentiality protections.",
      ],
    },
    {
      id: "retention",
      name: "6. Data retention",
      body: [
        "We retain personal information for as long as your account is active or as needed to provide the service, resolve disputes, enforce agreements, and meet legal requirements. Workspace content is retained while the workspace exists and may be deleted by workspace administrators.",
        "When information is deleted, it may remain in backup copies for a limited period until those backups expire or are securely overwritten. Log data is kept for a shorter period unless needed for security investigations.",
      ],
    },
    {
      id: "security",
      name: "7. Security",
      body: [
        "We use technical and organisational measures designed to protect personal information, including encrypted connections, access controls, workspace isolation, and monitoring for suspicious activity. However, no method of transmission or storage is completely secure, and we cannot guarantee absolute security.",
        "If you believe your account or workspace has been compromised, contact your workspace administrator and notify us at support@taskika.vims.space.",
      ],
    },
    {
      id: "your-rights",
      name: "8. Your rights and choices",
      body: [
        "Depending on your location, you may have the right to access, correct, update, delete, export, or obtain a copy of your personal information, to object to or restrict certain processing, and to withdraw consent where processing is based on consent.",
        "Workspace administrators may manage or delete workspace content and member accounts according to their own policies. If you contact a workspace administrator about content in a workspace, they may be able to resolve your request.",
        "To exercise your rights, contact us at support@taskika.vims.space. We may need to verify your identity before responding, and we will respond within a reasonable period required by applicable law.",
      ],
    },
    {
      id: "cookies",
      name: "9. Cookies and local storage",
      body: [
        "Taskika uses cookies and browser local storage that are necessary to keep you signed in, protect against cross-site request forgery, remember interface preferences, and maintain security. We do not use advertising cookies.",
        "You can control cookies through your browser settings, but disabling essential cookies may prevent you from signing in or using parts of the service.",
      ],
    },
    {
      id: "children",
      name: "10. Children's privacy",
      body: [
        "Taskika is not directed to children under the age of 16, and we do not knowingly collect personal information from children under 16. If you believe a child has provided personal information to us, please contact us so we can take appropriate steps to delete it.",
      ],
    },
    {
      id: "transfers",
      name: "11. International data transfers",
      body: [
        "Taskika may process and store information in countries other than the one where you live. Where we transfer personal information across borders, we take reasonable steps to ensure appropriate safeguards are in place as required by applicable law.",
      ],
    },
    {
      id: "third-party-links",
      name: "12. Third-party links and integrations",
      body: [
        "The service may contain links to third-party websites or allow you to connect third-party integrations. Those services are governed by their own privacy policies, and we are not responsible for their practices. We encourage you to review their policies before sharing information with them.",
      ],
    },
    {
      id: "changes",
      name: "13. Changes to this Privacy Policy",
      body: [
        'We may update this Privacy Policy from time to time. When we do, we will revise the "Last updated" date at the top of this page. If we make material changes, we will take reasonable steps to notify you through the service or by email before the changes take effect.',
      ],
    },
    {
      id: "contact",
      name: "14. Contact us",
      body: [
        "If you have questions, concerns, or requests regarding this Privacy Policy or how we handle personal information, please contact us at support@taskika.vims.space.",
      ],
    },
  ],
};

export const LEGAL_DOCUMENTS: LegalDocument[] = [TERMS_OF_SERVICE, PRIVACY_POLICY];
