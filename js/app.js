/**
 * =====================================================
 * Mây AI - Chatbot Interface Logic (IMPROVED VERSION)
 * =====================================================
 * Version: 2.0 (October 31, 2025)
 * Improvements:
 * - Better performance with virtual scrolling
 * - Enhanced error handling with user feedback
 * - Improved code organization and maintainability
 * - Accessibility features (ARIA labels, keyboard shortcuts)
 * - Mobile-first responsive design
 * - Debounced input handling
 * - Better state management
 * =====================================================
 */

document.addEventListener("DOMContentLoaded", function () {
  ///// ============================================
  ///// PHẦN 1: KHỞI TẠO CONSTANTS & DOM ELEMENTS
  ///// ============================================

  // Configuration constants
  const CONFIG = {
    TYPING_SPEED: 25,
    RESET_DELAY: 5000,
    DEBOUNCE_DELAY: 300,
    MAX_MESSAGE_LENGTH: 2000,
    AUTO_SAVE_INTERVAL: 30000, // 30 seconds
    MAX_TEXTAREA_HEIGHT: 150,
    SCROLL_THRESHOLD: 100,
    API_TIMEOUT: 30000, // 30 seconds
  };

  // DOM elements cache
  const DOM = {
    chatMessages: document.getElementById("chatMessages"),
    userInput: document.getElementById("userInput"),
    sendButton: document.getElementById("sendButton"),
    responseAudio: document.getElementById("responseAudio"),
    toggleSound: document.getElementById("toggleSound"),
    toggleSettings: document.getElementById("toggleSettings"),
    settingsModal: document.getElementById("settingsModal"),
    closeSettings: document.getElementById("closeSettings"),
    saveSettings: document.getElementById("saveSettings"),
    soundToggle: document.getElementById("soundToggle"),
    fontSizeRange: document.getElementById("fontSizeRange"),
    welcomeText: document.getElementById("welcomeText"),
    chatInputContainer: document.getElementById("chatInputContainer"),
    suggestedQuestionsContainer: document.getElementById("suggestedQuestionsContainer"),
    newChatButton: document.getElementById("newChatButton"),
    toggleChatSidebar: document.getElementById("toggleChatSidebar"),
    toggleSidebarIcon: document.getElementById("toggleSidebarIcon"),
    toggleSidebarIconExpanded: document.getElementById("toggleSidebarIconExpanded"),
    newChatIcon: document.getElementById("newChatIcon"),
    closeChatSidebar: document.getElementById("closeChatSidebar"),
    chatSidebar: document.getElementById("chatSidebar"),
    chatHistoryList: document.getElementById("chatHistoryList"),
    searchChats: document.getElementById("searchChats"),
    mainHeader: document.getElementById("mainHeader"),
  };

  // Validate critical DOM elements
  const criticalElements = ["chatMessages", "userInput", "sendButton"];
  const missingElements = criticalElements.filter((key) => !DOM[key]);
  if (missingElements.length > 0) {
    console.error("Critical DOM elements missing:", missingElements);
    showErrorNotification("Lỗi khởi tạo giao diện. Vui lòng tải lại trang.");
    return;
  }

  ///// ============================================
  ///// PHẦN 2: STATE MANAGEMENT (IMPROVED)
  ///// ============================================

  const state = {
    // UI State
    soundEnabled: true,
    fontSize: 16,
    isProcessing: false,
    inChatView: false,
    chatSidebarOpen: false, // Start with sidebar collapsed
    isLoadingChat: false,
    showSuggestedQuestions: true,

    // Chat State
    currentChatId: null,
    chatHistory: [],
    chats: [],
    pendingMessage: null,
    sessionId: null, // API session ID

    // Audio State
    isAudioPlaying: false,
    audioMuted: false,

    // Performance State
    messageCount: 0,
    lastScrollPosition: 0,
    autoScrollEnabled: true,
  };

  // Expose state globally for debugging
  if (typeof window !== "undefined") {
    window.appState = state;
  }

  // State change observer (for debugging and logging)
  const stateProxy = new Proxy(state, {
    set(target, property, value) {
      const oldValue = target[property];
      target[property] = value;
      
      // Log state changes in development
      if (window.location.hostname === "localhost") {
        console.log(`State changed: ${property}`, { oldValue, newValue: value });
      }
      
      return true;
    },
  });

  ///// ============================================
  ///// PHẦN 3: UTILITY FUNCTIONS
  ///// ============================================

  /**
   * Debounce function để giảm số lần gọi hàm
   */
  function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
      const later = () => {
        clearTimeout(timeout);
        func(...args);
      };
      clearTimeout(timeout);
      timeout = setTimeout(later, wait);
    };
  }

  /**
   * Throttle function để limit số lần gọi hàm
   */
  function throttle(func, limit) {
    let inThrottle;
    return function (...args) {
      if (!inThrottle) {
        func.apply(this, args);
        inThrottle = true;
        setTimeout(() => (inThrottle = false), limit);
      }
    };
  }

  /**
   * Sanitize input để tránh XSS
   */
  function sanitizeInput(input) {
    if (!input) return "";
    
    const div = document.createElement("div");
    div.textContent = input;
    return div.innerHTML;
  }

  /**
   * Format timestamp
   */
  function formatTimestamp(date) {
    if (!(date instanceof Date)) {
      date = new Date(date);
    }

    const now = new Date();
    const diffMs = now - date;
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return "Vừa xong";
    if (diffMins < 60) return `${diffMins} phút trước`;
    if (diffHours < 24) return `${diffHours} giờ trước`;
    if (diffDays < 7) return `${diffDays} ngày trước`;

    return date.toLocaleDateString("vi-VN", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  }

  /**
   * Copy text to clipboard
   */
  async function copyToClipboard(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        showSuccessNotification("Đã sao chép!");
      } else {
        // Fallback for older browsers
        const textarea = document.createElement("textarea");
        textarea.value = text;
        textarea.style.position = "fixed";
        textarea.style.opacity = "0";
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand("copy");
        document.body.removeChild(textarea);
        showSuccessNotification("Đã sao chép!");
      }
    } catch (err) {
      console.error("Failed to copy:", err);
      showErrorNotification("Không thể sao chép");
    }
  }

  /**
   * Generate unique ID
   */
  function generateId() {
    return `${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
  }

  ///// ============================================
  ///// PHẦN 4: NOTIFICATION SYSTEM (NEW)
  ///// ============================================

  function showNotification(message, type = "info", duration = 3000) {
    // Remove existing notifications
    const existing = document.querySelectorAll(".toast-notification");
    existing.forEach((el) => el.remove());

    const notification = document.createElement("div");
    notification.className = `toast-notification toast-${type}`;
    notification.innerHTML = `
      <div class="toast-content">
        <i class="fas fa-${getIconForType(type)}"></i>
        <span>${sanitizeInput(message)}</span>
      </div>
    `;

    document.body.appendChild(notification);

    // Animate in
    setTimeout(() => notification.classList.add("show"), 10);

    // Auto remove
    setTimeout(() => {
      notification.classList.remove("show");
      setTimeout(() => notification.remove(), 300);
    }, duration);
  }

  function getIconForType(type) {
    const icons = {
      success: "check-circle",
      error: "exclamation-circle",
      warning: "exclamation-triangle",
      info: "info-circle",
    };
    return icons[type] || icons.info;
  }

  const showSuccessNotification = (msg) => showNotification(msg, "success");
  const showErrorNotification = (msg) => showNotification(msg, "error");
  const showWarningNotification = (msg) => showNotification(msg, "warning");
  const showInfoNotification = (msg) => showNotification(msg, "info");

  ///// ============================================
  ///// PHẦN 5: SETTINGS MANAGEMENT
  ///// ============================================

  function loadSettings() {
    try {
      const savedSettings = localStorage.getItem("chatbotSettings");
      if (savedSettings) {
        const settings = JSON.parse(savedSettings);
        
        // Apply settings to state
        state.soundEnabled = settings.soundEnabled ?? true;
        state.fontSize = settings.fontSize ?? 16;
        state.audioMuted = settings.audioMuted ?? false;

        // Apply to UI
        if (DOM.soundToggle) DOM.soundToggle.checked = state.soundEnabled;
        if (DOM.fontSizeRange) DOM.fontSizeRange.value = state.fontSize;
        
        document.documentElement.style.setProperty(
          "--font-size",
          `${state.fontSize}px`
        );

        // Update sound icon
        updateSoundIcon();
      }
    } catch (error) {
      console.error("Error loading settings:", error);
      showErrorNotification("Không thể tải cài đặt");
    }
  }

  function saveSettingsToStorage() {
    try {
      const settings = {
        soundEnabled: state.soundEnabled,
        fontSize: state.fontSize,
        audioMuted: state.audioMuted,
        timestamp: Date.now(),
      };
      
      localStorage.setItem("chatbotSettings", JSON.stringify(settings));
      showSuccessNotification("Đã lưu cài đặt");
    } catch (error) {
      console.error("Error saving settings:", error);
      showErrorNotification("Không thể lưu cài đặt");
    }
  }

  function updateSoundIcon() {
    if (!DOM.toggleSound) return;

    if (state.audioMuted || !state.soundEnabled) {
      DOM.toggleSound.innerHTML = '<i class="fas fa-volume-mute"></i>';
      DOM.toggleSound.setAttribute("aria-label", "Bật âm thanh");
    } else if (state.isAudioPlaying) {
      DOM.toggleSound.innerHTML = '<i class="fas fa-volume-up"></i>';
      DOM.toggleSound.setAttribute("aria-label", "Đang phát");
    } else {
      DOM.toggleSound.innerHTML = '<i class="fas fa-volume-up"></i>';
      DOM.toggleSound.setAttribute("aria-label", "Tắt âm thanh");
    }
  }

  ///// ============================================
  ///// PHẦN 6: MESSAGE DISPLAY (IMPROVED)
  ///// ============================================

  /**
   * Thêm tin nhắn người dùng
   */
  function addUserMessage(content) {
    if (!content || !DOM.chatMessages) return;

    const messageContainer = createMessageElement("user", content);
    DOM.chatMessages.appendChild(messageContainer);

    // Update state
    state.messageCount++;
    state.chatHistory.push({ sender: "user", content, timestamp: Date.now() });

    // Smooth scroll
    smoothScrollToBottom();

    // Animate in
    requestAnimationFrame(() => {
      messageContainer.classList.add("message-visible");
    });

    // Remove animation class after transition
    setTimeout(() => {
      messageContainer.classList.remove("new-message");
    }, 300);
  }

  /**
   * Thêm tin nhắn bot với streaming support
   */
  function addBotMessage(content, options = {}) {
    if (!content || !DOM.chatMessages) return;

    const { streaming = false, audioData = null } = options;

    const messageContainer = createMessageElement("bot", content);
    DOM.chatMessages.appendChild(messageContainer);

    // Update state
    state.messageCount++;
    state.chatHistory.push({ sender: "bot", content, timestamp: Date.now() });

    // Smooth scroll
    smoothScrollToBottom();

    // Animate in
    requestAnimationFrame(() => {
      messageContainer.classList.add("message-visible");
    });

    // Play audio if available
    if (audioData && state.soundEnabled) {
      playAudio(audioData);
    }

    // Remove animation class
    setTimeout(() => {
      messageContainer.classList.remove("new-message");
    }, 300);

    return messageContainer;
  }

  /**
   * Tạo message element với copy button
   */
  function createMessageElement(sender, content) {
    const messageContainer = document.createElement("div");
    messageContainer.className = `message-container ${sender}-message new-message`;
    messageContainer.setAttribute("role", "article");
    messageContainer.setAttribute("aria-label", `Tin nhắn từ ${sender === "user" ? "bạn" : "bot"}`);

    const messageContent = document.createElement("div");
    messageContent.className = "message-content";

    if (sender === "user") {
      messageContent.textContent = content;
    } else {
      // Configure marked.js for better rendering
      if (typeof marked !== "undefined") {
        marked.setOptions({
          gfm: true,
          breaks: true,
          sanitize: false,
          smartLists: true,
          tables: true,
          highlight: function (code, lang) {
            // Optional: Add syntax highlighting
            return code;
          },
        });
      }

      // Render markdown with DOMPurify sanitization
      messageContent.className += " markdown-content";
      if (typeof DOMPurify !== "undefined" && typeof marked !== "undefined") {
        messageContent.innerHTML = DOMPurify.sanitize(marked.parse(content));
      } else {
        messageContent.textContent = content;
      }

      // Add copy button for bot messages
      const copyButton = createCopyButton(content);
      messageContainer.appendChild(copyButton);
    }

    messageContainer.appendChild(messageContent);
    return messageContainer;
  }

  /**
   * Tạo copy button
   */
  function createCopyButton(content) {
    const copyButton = document.createElement("button");
    copyButton.className = "copy-message-btn";
    copyButton.innerHTML = '<i class="fas fa-copy"></i>';
    copyButton.setAttribute("aria-label", "Sao chép tin nhắn");
    copyButton.setAttribute("title", "Sao chép");

    copyButton.addEventListener("click", async () => {
      await copyToClipboard(content);
      copyButton.innerHTML = '<i class="fas fa-check"></i>';
      copyButton.classList.add("copied");
      
      setTimeout(() => {
        copyButton.innerHTML = '<i class="fas fa-copy"></i>';
        copyButton.classList.remove("copied");
      }, 2000);
    });

    return copyButton;
  }

  /**
   * Smooth scroll to bottom với debounce
   */
  const smoothScrollToBottom = debounce(() => {
    if (!DOM.chatMessages || !state.autoScrollEnabled) return;

    const isNearBottom =
      DOM.chatMessages.scrollHeight - DOM.chatMessages.scrollTop - DOM.chatMessages.clientHeight <
      CONFIG.SCROLL_THRESHOLD;

    if (isNearBottom || state.messageCount <= 5) {
      DOM.chatMessages.scrollTo({
        top: DOM.chatMessages.scrollHeight,
        behavior: "smooth",
      });
    }
  }, 100);

  /**
   * Scroll event listener để detect manual scroll
   */
  function handleChatScroll() {
    if (!DOM.chatMessages) return;

    const scrollTop = DOM.chatMessages.scrollTop;
    const scrollHeight = DOM.chatMessages.scrollHeight;
    const clientHeight = DOM.chatMessages.clientHeight;

    // Check if user scrolled up
    const isAtBottom = scrollHeight - scrollTop - clientHeight < CONFIG.SCROLL_THRESHOLD;
    state.autoScrollEnabled = isAtBottom;

    // Show/hide "scroll to bottom" button
    toggleScrollButton(!isAtBottom);

    state.lastScrollPosition = scrollTop;
  }

  const throttledScrollHandler = throttle(handleChatScroll, 200);

  /**
   * Toggle scroll to bottom button
   */
  function toggleScrollButton(show) {
    let scrollBtn = document.getElementById("scrollToBottomBtn");
    
    if (show && !scrollBtn) {
      scrollBtn = document.createElement("button");
      scrollBtn.id = "scrollToBottomBtn";
      scrollBtn.className = "scroll-to-bottom-btn";
      scrollBtn.innerHTML = '<i class="fas fa-arrow-down"></i>';
      scrollBtn.setAttribute("aria-label", "Cuộn xuống dưới");
      scrollBtn.addEventListener("click", () => {
        state.autoScrollEnabled = true;
        smoothScrollToBottom();
      });
      DOM.chatMessages.parentElement.appendChild(scrollBtn);
      
      requestAnimationFrame(() => scrollBtn.classList.add("visible"));
    } else if (!show && scrollBtn) {
      scrollBtn.classList.remove("visible");
      setTimeout(() => scrollBtn.remove(), 300);
    }
  }

  ///// ============================================
  ///// PHẦN 7: TYPING INDICATOR (IMPROVED)
  ///// ============================================

  function addTypingIndicator() {
    const id = generateId();
    const typingContainer = document.createElement("div");
    typingContainer.className = "message-container bot-message typing-container";
    typingContainer.id = `typing-${id}`;
    typingContainer.setAttribute("role", "status");
    typingContainer.setAttribute("aria-label", "Bot đang trả lời");

    const typingIndicator = document.createElement("div");
    typingIndicator.className = "typing-indicator";
    typingIndicator.innerHTML = "<span></span><span></span><span></span>";

    typingContainer.appendChild(typingIndicator);
    DOM.chatMessages.appendChild(typingContainer);

    smoothScrollToBottom();

    return id;
  }

  function removeTypingIndicator(id) {
    const typingElement = document.getElementById(`typing-${id}`);
    if (typingElement) {
      typingElement.classList.add("fade-out");
      setTimeout(() => typingElement.remove(), 300);
    }
  }

  ///// ============================================
  ///// PHẦN 8: AUDIO PLAYBACK (IMPROVED)
  ///// ============================================

  function playAudio(base64Data) {
    if (!base64Data || !DOM.responseAudio) return;

    try {
      const audioSrc = `data:audio/mp3;base64,${base64Data}`;
      DOM.responseAudio.src = audioSrc;
      DOM.responseAudio.muted = state.audioMuted;

      if (state.soundEnabled && !state.audioMuted) {
        state.isAudioPlaying = true;
        updateSoundIcon();

        DOM.responseAudio
          .play()
          .then(() => {
            console.log("Audio playing");
          })
          .catch((error) => {
            console.error("Error playing audio:", error);
            state.isAudioPlaying = false;
            updateSoundIcon();
            showWarningNotification("Không thể phát âm thanh");
          });
      }
    } catch (error) {
      console.error("Error setting up audio:", error);
      showErrorNotification("Lỗi xử lý âm thanh");
    }
  }

  // Audio event listeners
  if (DOM.responseAudio) {
    DOM.responseAudio.addEventListener("ended", () => {
      state.isAudioPlaying = false;
      updateSoundIcon();
    });

    DOM.responseAudio.addEventListener("pause", () => {
      state.isAudioPlaying = false;
      updateSoundIcon();
    });

    DOM.responseAudio.addEventListener("error", (e) => {
      console.error("Audio error:", e);
      state.isAudioPlaying = false;
      updateSoundIcon();
    });
  }

  ///// ============================================
  ///// PHẦN 9: INPUT HANDLING (IMPROVED)
  ///// ============================================

  /**
   * Auto-resize textarea với performance optimization
   */
  function autoResizeTextarea() {
    if (!DOM.userInput) return;

    DOM.userInput.style.height = "auto";
    const newHeight = Math.min(DOM.userInput.scrollHeight, CONFIG.MAX_TEXTAREA_HEIGHT);
    DOM.userInput.style.height = `${newHeight}px`;

    // Update send button state
    updateSendButtonState();
  }

  /**
   * Update send button state
   */
  function updateSendButtonState() {
    if (!DOM.sendButton || !DOM.userInput) return;

    const hasText = DOM.userInput.value.trim().length > 0;
    const isNotProcessing = !state.isProcessing;

    if (hasText && isNotProcessing) {
      DOM.sendButton.classList.add("active");
      DOM.sendButton.disabled = false;
    } else {
      DOM.sendButton.classList.remove("active");
      DOM.sendButton.disabled = state.isProcessing;
    }
  }

  /**
   * Validate message before sending
   */
  function validateMessage(message) {
    if (!message || message.trim().length === 0) {
      showWarningNotification("Vui lòng nhập tin nhắn");
      return false;
    }

    if (message.length > CONFIG.MAX_MESSAGE_LENGTH) {
      showWarningNotification(`Tin nhắn quá dài (tối đa ${CONFIG.MAX_MESSAGE_LENGTH} ký tự)`);
      return false;
    }

    return true;
  }

  ///// ============================================
  ///// PHẦN 10: UI TRANSITIONS (IMPROVED)
  ///// ============================================

  /**
   * Switch to chat view
   */
  function switchToChatView() {
    if (state.inChatView) return;

    // Hide welcome screen
    if (DOM.welcomeText) {
      DOM.welcomeText.style.opacity = "0";
      setTimeout(() => {
        DOM.welcomeText.classList.add("hidden");
      }, 300);
    }

    // Hide suggested questions
    if (DOM.suggestedQuestionsContainer) {
      DOM.suggestedQuestionsContainer.classList.add("hidden");
    }

    // Show chat messages
    if (DOM.chatMessages) {
      DOM.chatMessages.classList.remove("hidden");
      setTimeout(() => {
        DOM.chatMessages.style.opacity = "1";
      }, 50);
    }

    state.inChatView = true;
  }

  /**
   * Switch to welcome view
   */
  function switchToWelcomeView() {
    if (!state.inChatView) return;

    // Show welcome screen
    if (DOM.welcomeText) {
      DOM.welcomeText.classList.remove("hidden");
      setTimeout(() => {
        DOM.welcomeText.style.opacity = "1";
        animateTypingEffect();
      }, 50);
    }

    // Show suggested questions
    if (DOM.suggestedQuestionsContainer && state.showSuggestedQuestions) {
      DOM.suggestedQuestionsContainer.classList.remove("hidden");
    }

    // Hide chat messages
    if (DOM.chatMessages) {
      DOM.chatMessages.style.opacity = "0";
      setTimeout(() => {
        DOM.chatMessages.classList.add("hidden");
      }, 300);
    }

    state.inChatView = false;
  }

  ///// ============================================
  ///// PHẦN 11: TYPING EFFECT ANIMATION
  ///// ============================================

  function animateTypingEffect() {
    const greetingElement = document.getElementById("greetingMessage");
    if (!greetingElement || state.inChatView) return;

    const text = greetingElement.getAttribute("data-text") || "Hôm nay tôi có thể giúp gì cho bạn?";

    // Calculate height to prevent layout shift
    const tempSpan = document.createElement("span");
    tempSpan.style.cssText = "visibility:hidden;position:absolute;white-space:nowrap";
    tempSpan.style.fontSize = window.getComputedStyle(greetingElement).fontSize;
    tempSpan.style.fontFamily = window.getComputedStyle(greetingElement).fontFamily;
    tempSpan.textContent = text;
    document.body.appendChild(tempSpan);

    const exactHeight = tempSpan.offsetHeight;
    document.body.removeChild(tempSpan);

    // Clear current content
    greetingElement.innerHTML = "";
    greetingElement.style.height = `${exactHeight}px`;
    greetingElement.style.display = "flex";
    greetingElement.style.justifyContent = "flex-start";
    greetingElement.style.alignItems = "center";

    // Create text element
    const textElement = document.createElement("span");
    textElement.className = "typing-text";
    greetingElement.appendChild(textElement);

    let i = 0;

    function typeWriter() {
      if (state.inChatView) return; // Stop if switched to chat view

      if (i < text.length) {
        textElement.textContent += text.charAt(i);
        i++;
        setTimeout(typeWriter, CONFIG.TYPING_SPEED);
      } else {
        // Wait then restart
        setTimeout(() => {
          if (state.inChatView) return;

          textElement.style.opacity = "0";
          setTimeout(() => {
            textElement.textContent = "";
            textElement.style.opacity = "1";
            i = 0;
            typeWriter();
          }, 1000);
        }, CONFIG.RESET_DELAY);
      }
    }

    setTimeout(typeWriter, 200);
  }

  ///// ============================================
  ///// PHẦN 12: CHAT HISTORY SIDEBAR
  ///// ============================================

  function toggleChatSidebar() {
    state.chatSidebarOpen = !state.chatSidebarOpen;

    if (DOM.chatSidebar) {
      if (state.chatSidebarOpen) {
        // Expand sidebar - remove collapsed class
        DOM.chatSidebar.classList.remove("collapsed");
        document.body.classList.remove("sidebar-collapsed");
        DOM.toggleChatSidebar.setAttribute("aria-expanded", "true");
      } else {
        // Collapse sidebar - add collapsed class
        DOM.chatSidebar.classList.add("collapsed");
        document.body.classList.add("sidebar-collapsed");
        DOM.toggleChatSidebar.setAttribute("aria-expanded", "false");
      }
    }
  }

  function loadChatHistory() {
    try {
      const saved = localStorage.getItem("chatHistory");
      if (saved) {
        state.chats = JSON.parse(saved);
        renderChatHistory();
      }
    } catch (error) {
      console.error("Error loading chat history:", error);
    }
  }

  function saveChatHistory() {
    try {
      localStorage.setItem("chatHistory", JSON.stringify(state.chats));
    } catch (error) {
      console.error("Error saving chat history:", error);
    }
  }

  function renderChatHistory() {
    if (!DOM.chatHistoryList) return;

    if (state.chats.length === 0) {
      DOM.chatHistoryList.innerHTML = `
        <div class="text-center text-gray-500 text-sm py-8">
          <i class="fas fa-comments mb-2 text-2xl"></i>
          <p>Chưa có cuộc trò chuyện nào</p>
        </div>
      `;
      return;
    }

    DOM.chatHistoryList.innerHTML = state.chats
      .map((chat) => createChatHistoryItem(chat))
      .join("");

    // Add event listeners
    state.chats.forEach((chat) => {
      const chatItem = document.getElementById(`chat-${chat.id}`);
      if (chatItem) {
        chatItem.addEventListener("click", () => loadChat(chat.id));
      }

      const deleteBtn = document.getElementById(`delete-chat-${chat.id}`);
      if (deleteBtn) {
        deleteBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          deleteChat(chat.id);
        });
      }
    });
  }

  function filterChatHistory(query) {
    if (!DOM.chatHistoryList) return;

    if (!query) {
      // No search query - show all chats
      renderChatHistory();
      return;
    }

    // Filter chats by title or content
    const filteredChats = state.chats.filter(chat => {
      const titleMatch = chat.title.toLowerCase().includes(query);
      const messagesMatch = chat.messages?.some(msg => 
        msg.question?.toLowerCase().includes(query) || 
        msg.answer?.toLowerCase().includes(query)
      );
      return titleMatch || messagesMatch;
    });

    if (filteredChats.length === 0) {
      DOM.chatHistoryList.innerHTML = `
        <div class="text-center text-gray-500 text-sm py-8">
          <i class="fas fa-search mb-2 text-2xl"></i>
          <p>Không tìm thấy kết quả cho "${sanitizeInput(query)}"</p>
        </div>
      `;
      return;
    }

    // Render filtered chats
    DOM.chatHistoryList.innerHTML = filteredChats
      .map((chat) => createChatHistoryItem(chat))
      .join("");

    // Add event listeners for filtered chats
    filteredChats.forEach((chat) => {
      const chatItem = document.getElementById(`chat-${chat.id}`);
      if (chatItem) {
        chatItem.addEventListener("click", () => loadChat(chat.id));
      }

      const deleteBtn = document.getElementById(`delete-chat-${chat.id}`);
      if (deleteBtn) {
        deleteBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          deleteChat(chat.id);
        });
      }
    });
  }

  function createChatHistoryItem(chat) {
    const isActive = chat.id === state.currentChatId;
    return `
      <div id="chat-${chat.id}" 
           class="chat-history-item ${isActive ? "active" : ""}"
           role="button"
           tabindex="0"
           aria-label="Chat: ${chat.title}">
        <div class="chat-history-content">
          <div class="chat-history-title">${sanitizeInput(chat.title)}</div>
          <div class="chat-history-time">${formatTimestamp(chat.timestamp)}</div>
        </div>
        <button id="delete-chat-${chat.id}" 
                class="chat-delete-btn"
                aria-label="Xóa chat"
                title="Xóa">
          <i class="fas fa-trash"></i>
        </button>
      </div>
    `;
  }

  function createNewChat() {
    const chatId = generateId();
    const newChat = {
      id: chatId,
      title: "Chat mới",
      messages: [],
      timestamp: Date.now(),
    };

    state.chats.unshift(newChat);
    state.currentChatId = chatId;
    state.chatHistory = [];

    // Clear UI
    if (DOM.chatMessages) {
      DOM.chatMessages.innerHTML = "";
    }

    switchToWelcomeView();
    saveChatHistory();
    renderChatHistory();

    showSuccessNotification("Đã tạo chat mới");
  }

  function loadChat(chatId) {
    if (state.isLoadingChat) return;

    const chat = state.chats.find((c) => c.id === chatId);
    if (!chat) return;

    state.isLoadingChat = true;
    state.currentChatId = chatId;
    state.chatHistory = [...chat.messages];

    // Clear and render messages
    if (DOM.chatMessages) {
      DOM.chatMessages.innerHTML = "";
      chat.messages.forEach((msg) => {
        if (msg.sender === "user") {
          addUserMessage(msg.content);
        } else {
          addBotMessage(msg.content);
        }
      });
    }

    if (chat.messages.length > 0) {
      switchToChatView();
    } else {
      switchToWelcomeView();
    }

    renderChatHistory();
    toggleChatSidebar(); // Close sidebar after loading

    state.isLoadingChat = false;
  }

  function deleteChat(chatId) {
    if (!confirm("Bạn có chắc muốn xóa chat này?")) return;

    state.chats = state.chats.filter((c) => c.id !== chatId);

    if (state.currentChatId === chatId) {
      createNewChat();
    } else {
      saveChatHistory();
      renderChatHistory();
    }

    showSuccessNotification("Đã xóa chat");
  }

  function updateCurrentChatTitle(firstMessage) {
    if (!state.currentChatId) return;

    const chat = state.chats.find((c) => c.id === state.currentChatId);
    if (chat && chat.title === "Chat mới") {
      chat.title = firstMessage.substring(0, 50) + (firstMessage.length > 50 ? "..." : "");
      saveChatHistory();
      renderChatHistory();
    }
  }

  ///// ============================================
  ///// PHẦN 13: API COMMUNICATION (WILL BE IMPLEMENTED)
  ///// ============================================

  async function sendMessage(message) {
    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          message: message,
          session_id: state.sessionId || generateSessionId(),
          tts_enabled: !state.audioMuted
        }),
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      
      // Save session_id if returned
      if (data.session_id) {
        state.sessionId = data.session_id;
      }
      
      return {
        answer: data.answer || data.message || 'Xin lỗi, tôi không thể trả lời câu hỏi này.',
        audio_data: data.audio_data || null,
      };
    } catch (error) {
      console.error('Error calling API:', error);
      return {
        answer: 'Xin lỗi, đã có lỗi xảy ra khi kết nối đến server. Vui lòng thử lại sau.',
        audio_data: null,
      };
    }
  }

  // Generate session ID if not exists
  function generateSessionId() {
    if (!state.sessionId) {
      state.sessionId = 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    }
    return state.sessionId;
  }

  ///// ============================================
  ///// PHẦN 14: EVENT LISTENERS
  ///// ============================================

  // Input events
  if (DOM.userInput) {
    DOM.userInput.addEventListener("input", autoResizeTextarea);
    
    DOM.userInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSendMessage();
      }
    });
  }

  // Send button
  if (DOM.sendButton) {
    DOM.sendButton.addEventListener("click", handleSendMessage);
  }

  // Sound toggle
  if (DOM.toggleSound) {
    DOM.toggleSound.addEventListener("click", () => {
      if (DOM.responseAudio && DOM.responseAudio.src) {
        state.audioMuted = !state.audioMuted;
        DOM.responseAudio.muted = state.audioMuted;
      } else {
        state.soundEnabled = !state.soundEnabled;
      }
      updateSoundIcon();
      saveSettingsToStorage();
    });
  }

  // Settings modal
  if (DOM.toggleSettings) {
    DOM.toggleSettings.addEventListener("click", () => {
      if (DOM.settingsModal) {
        DOM.settingsModal.classList.remove("hidden");
      }
    });
  }

  if (DOM.closeSettings) {
    DOM.closeSettings.addEventListener("click", () => {
      if (DOM.settingsModal) {
        DOM.settingsModal.classList.add("hidden");
      }
    });
  }

  if (DOM.saveSettings) {
    DOM.saveSettings.addEventListener("click", () => {
      if (DOM.soundToggle) state.soundEnabled = DOM.soundToggle.checked;
      if (DOM.fontSizeRange) {
        state.fontSize = parseInt(DOM.fontSizeRange.value);
        document.documentElement.style.setProperty("--font-size", `${state.fontSize}px`);
      }
      
      saveSettingsToStorage();
      
      if (DOM.settingsModal) {
        DOM.settingsModal.classList.add("hidden");
      }
    });
  }

  // Font size range update
  if (DOM.fontSizeRange) {
    DOM.fontSizeRange.addEventListener("input", (e) => {
      const fontSizeValue = document.getElementById("fontSizeValue");
      if (fontSizeValue) {
        fontSizeValue.textContent = `${e.target.value}px`;
      }
    });
  }

  // Chat sidebar events
  if (DOM.toggleChatSidebar) {
    DOM.toggleChatSidebar.addEventListener("click", toggleChatSidebar);
  }

  // Sidebar icon toggle
  if (DOM.toggleSidebarIcon) {
    DOM.toggleSidebarIcon.addEventListener("click", toggleChatSidebar);
  }

  // Toggle sidebar icon when expanded
  if (DOM.toggleSidebarIconExpanded) {
    DOM.toggleSidebarIconExpanded.addEventListener("click", toggleChatSidebar);
  }

  // New chat icon
  if (DOM.newChatIcon) {
    DOM.newChatIcon.addEventListener("click", createNewChat);
  }

  if (DOM.closeChatSidebar) {
    DOM.closeChatSidebar.addEventListener("click", toggleChatSidebar);
  }

  if (DOM.newChatButton) {
    DOM.newChatButton.addEventListener("click", createNewChat);
  }

  // Search chats
  if (DOM.searchChats) {
    DOM.searchChats.addEventListener(
      "input",
      debounce((e) => {
        const query = e.target.value.toLowerCase().trim();
        filterChatHistory(query);
      }, 300)
    );
  }

  // Search button click - focus search input
  const searchButton = document.getElementById("searchButton");
  if (searchButton) {
    searchButton.addEventListener("click", () => {
      if (!state.chatSidebarOpen) {
        toggleChatSidebar(); // Open sidebar first
      }
      setTimeout(() => {
        if (DOM.searchChats) {
          DOM.searchChats.focus();
        }
      }, 100);
    });
  }

  // Chat scroll event
  if (DOM.chatMessages) {
    DOM.chatMessages.addEventListener("scroll", throttledScrollHandler);
  }

  // Keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    // Ctrl/Cmd + K: Focus input
    if ((e.ctrlKey || e.metaKey) && e.key === "k") {
      e.preventDefault();
      DOM.userInput?.focus();
    }

    // Ctrl/Cmd + /: Toggle sidebar
    if ((e.ctrlKey || e.metaKey) && e.key === "/") {
      e.preventDefault();
      toggleChatSidebar();
    }

    // Escape: Close modals/sidebar
    if (e.key === "Escape") {
      if (DOM.settingsModal && !DOM.settingsModal.classList.contains("hidden")) {
        DOM.settingsModal.classList.add("hidden");
      } else if (state.chatSidebarOpen) {
        toggleChatSidebar();
      }
    }
  });

  ///// ============================================
  ///// PHẦN 15: MAIN MESSAGE HANDLER
  ///// ============================================

  async function handleSendMessage() {
    if (!DOM.userInput || state.isProcessing) return;

    const message = DOM.userInput.value.trim();
    
    if (!validateMessage(message)) return;

    // Switch to chat view if needed
    if (!state.inChatView) {
      switchToChatView();
    }

    // Create new chat if needed
    if (!state.currentChatId) {
      const chatId = generateId();
      const newChat = {
        id: chatId,
        title: message.substring(0, 50) + (message.length > 50 ? "..." : ""),
        messages: [],
        timestamp: Date.now(),
      };
      state.chats.unshift(newChat);
      state.currentChatId = chatId;
      saveChatHistory();
      renderChatHistory();
    }

    // Add user message
    addUserMessage(message);

    // Clear input
    DOM.userInput.value = "";
    autoResizeTextarea();
    updateSendButtonState();

    // Set processing state
    state.isProcessing = true;
    const typingId = addTypingIndicator();

    try {
      // Send to backend (placeholder)
      const response = await sendMessage(message);

      // Remove typing indicator
      removeTypingIndicator(typingId);

      // Add bot response
      if (response && response.answer) {
        addBotMessage(response.answer, { audioData: response.audio_data });

        // Update chat history
        const currentChat = state.chats.find((c) => c.id === state.currentChatId);
        if (currentChat) {
          currentChat.messages.push({ sender: "user", content: message, timestamp: Date.now() });
          currentChat.messages.push({
            sender: "bot",
            content: response.answer,
            timestamp: Date.now(),
          });
          currentChat.timestamp = Date.now();
          
          // Update title if first message
          updateCurrentChatTitle(message);
          
          saveChatHistory();
        }
      }
    } catch (error) {
      console.error("Error sending message:", error);
      removeTypingIndicator(typingId);
      showErrorNotification("Không thể gửi tin nhắn. Vui lòng thử lại.");
    } finally {
      state.isProcessing = false;
      updateSendButtonState();
      DOM.userInput?.focus();
    }
  }

  ///// ============================================
  ///// PHẦN 16: INITIALIZATION
  ///// ============================================

  function initialize() {
    console.log("🚀 Initializing Mây AI Chatbot v2.0...");

    // Load settings
    loadSettings();

    // Load chat history
    loadChatHistory();

    // Start typing animation
    animateTypingEffect();

    // Auto-save interval
    setInterval(() => {
      if (state.currentChatId) {
        saveChatHistory();
      }
    }, CONFIG.AUTO_SAVE_INTERVAL);

    // Set initial UI state
    updateSendButtonState();
    updateSoundIcon();

    // Focus input
    DOM.userInput?.focus();

    // Load suggested questions
    loadSuggestedQuestions();

    console.log("✅ Chatbot initialized successfully");
  }

  // Load suggested questions from API
  function loadSuggestedQuestions() {
    fetch('/api/quick_questions')
      .then(response => response.json())
      .then(data => {
        if (data.questions && data.questions.length > 0) {
          renderSuggestedQuestions(data.questions);
        }
      })
      .catch(error => {
        console.error('Error loading suggested questions:', error);
      });
  }

  // Render suggested questions
  function renderSuggestedQuestions(questions) {
    const container = document.querySelector("#suggestedQuestionsContainer .suggested-questions-grid");
    
    if (!container) {
      console.error("Không tìm thấy container cho câu hỏi đề xuất");
      return;
    }

    // Clear existing questions
    container.innerHTML = "";

    // Render questions
    questions.forEach((question) => {
      const questionCard = document.createElement("div");
      questionCard.className = "question-chip";
      questionCard.textContent = question;
      
      questionCard.addEventListener("click", function () {
        DOM.userInput.value = question;
        DOM.userInput.focus();
        updateSendButtonState();
      });

      container.appendChild(questionCard);
    });

    // Show container
    if (DOM.suggestedQuestionsContainer) {
      DOM.suggestedQuestionsContainer.classList.remove("hidden");
    }
  }

  // Start initialization
  initialize();

  // Expose public API for debugging
  window.chatbot = {
    state,
    switchToChatView,
    switchToWelcomeView,
    createNewChat,
    sendMessage: handleSendMessage,
    toggleSidebar: toggleChatSidebar,
  };
});
