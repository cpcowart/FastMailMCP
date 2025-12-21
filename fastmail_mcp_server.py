#!/usr/bin/env python3

import asyncio
import sys
import json
import os
from typing import Any, Dict, List, Optional, Union
import httpx
from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server import NotificationOptions, Server
import mcp.server.stdio

# FastMail JMAP API configuration
FASTMAIL_API_URL = "https://api.fastmail.com/jmap/api/"
FASTMAIL_SESSION_URL = "https://api.fastmail.com/jmap/session"

class FastMailMCPServer:
    def __init__(self):
        self.server = Server("fastmail-mcp-server")
        # Check for environment variable for autoconfiguration
        self.api_token: Optional[str] = os.environ.get("FASTMAIL_API_TOKEN")
        self.account_id: Optional[str] = None
        self.session_data: Optional[Dict[str, Any]] = None
        
        self.setup_handlers()

    def setup_handlers(self):
        @self.server.list_tools()
        async def handle_list_tools() -> List[types.Tool]:
            return [
                types.Tool(
                    name="configure_fastmail",
                    description="Configure FastMail API credentials",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "apiToken": {
                                "type": "string",
                                "description": "FastMail API token from Settings > Privacy & Security > Integrations"
                            },
                            "accountId": {
                                "type": "string", 
                                "description": "Optional: FastMail account ID (will be auto-detected if not provided)"
                            }
                        },
                        "required": ["apiToken"]
                    }
                ),
                types.Tool(
                    name="list_mailboxes",
                    description="List all mailboxes/folders in the FastMail account with names, roles, and counts",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "role": {
                                "type": "string",
                                "description": "Filter by mailbox role: inbox, drafts, sent, trash, archive, junk"
                            }
                        }
                    }
                ),
                types.Tool(
                    name="find_mailbox",
                    description="Find a specific mailbox by name or role",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Name of the mailbox to find (supports partial matching)"
                            },
                            "role": {
                                "type": "string", 
                                "description": "Mailbox role: inbox, drafts, sent, trash, archive, junk"
                            }
                        }
                    }
                ),
                types.Tool(
                    name="get_emails",
                    description="Get emails from a specific mailbox or folder",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "mailboxId": {
                                "type": "string",
                                "description": "ID of the mailbox (use find_mailbox or list_mailboxes to get ID)"
                            },
                            "mailboxName": {
                                "type": "string",
                                "description": "Name of the mailbox (alternative to mailboxId)"
                            },
                            "limit": {
                                "type": "number",
                                "description": "Maximum number of emails to retrieve",
                                "default": 20
                            },
                            "offset": {
                                "type": "number",
                                "description": "Number of emails to skip before returning results (for pagination)",
                                "default": 0
                            },
                            "ascending": {
                                "type": "boolean",
                                "description": "Sort emails in ascending order by date (oldest first). Default is false (newest first)",
                                "default": False
                            },
                            "includeBody": {
                                "type": "boolean",
                                "description": "Include email body content",
                                "default": False
                            },
                            "unread": {
                                "type": "boolean",
                                "description": "Filter to show only unread emails"
                            }
                        }
                    }
                ),
                types.Tool(
                    name="search_emails",
                    description="Search emails by keyword, sender, subject, or other criteria",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "keyword": {
                                "type": "string",
                                "description": "Text to search for in email content, subject, from/to fields"
                            },
                            "from_email": {
                                "type": "string",
                                "description": "Search emails from specific sender"
                            },
                            "to_email": {
                                "type": "string",
                                "description": "Search emails sent to specific recipient"
                            },
                            "subject": {
                                "type": "string",
                                "description": "Search emails by subject"
                            },
                            "mailboxId": {
                                "type": "string",
                                "description": "Limit search to specific mailbox"
                            },
                            "inMailboxes": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Filter emails that are in ALL of these mailboxes (by name or ID) - AND logic"
                            },
                            "notInMailboxes": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Filter emails that are NOT in any of these mailboxes (by name or ID)"
                            },
                            "hasAttachment": {
                                "type": "boolean",
                                "description": "Filter emails with/without attachments"
                            },
                            "before": {
                                "type": "string",
                                "description": "Find emails before this date (YYYY-MM-DD format)"
                            },
                            "after": {
                                "type": "string",
                                "description": "Find emails after this date (YYYY-MM-DD format)"
                            },
                            "unread": {
                                "type": "boolean",
                                "description": "Filter to show only unread emails"
                            },
                            "limit": {
                                "type": "number",
                                "description": "Maximum number of results",
                                "default": 20
                            },
                            "offset": {
                                "type": "number",
                                "description": "Number of results to skip before returning (for pagination)",
                                "default": 0
                            },
                            "ascending": {
                                "type": "boolean",
                                "description": "Sort results in ascending order by date (oldest first). Default is false (newest first)",
                                "default": False
                            },
                            "includeBody": {
                                "type": "boolean",
                                "description": "Include email body content",
                                "default": False
                            }
                        }
                    }
                ),
                types.Tool(
                    name="get_email_body",
                    description="Get the full body content of a specific email",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to retrieve body for"
                            },
                            "format": {
                                "type": "string",
                                "description": "Body format: text, html, or both",
                                "default": "text"
                            }
                        },
                        "required": ["emailId"]
                    }
                ),
                types.Tool(
                    name="send_email",
                    description="Send an email through FastMail",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "to": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Recipient email addresses"
                            },
                            "cc": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "CC email addresses"
                            },
                            "bcc": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "BCC email addresses"
                            },
                            "subject": {
                                "type": "string",
                                "description": "Email subject"
                            },
                            "body": {
                                "type": "string",
                                "description": "Email body content"
                            },
                            "isHtml": {
                                "type": "boolean",
                                "description": "Whether the body is HTML format",
                                "default": False
                            }
                        },
                        "required": ["to", "subject", "body"]
                    }
                ),
                types.Tool(
                    name="mark_email_read",
                    description="Mark an email as read",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to mark as read"
                            }
                        },
                        "required": ["emailId"]
                    }
                ),
                types.Tool(
                    name="mark_email_unread",
                    description="Mark an email as unread",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to mark as unread"
                            }
                        },
                        "required": ["emailId"]
                    }
                ),
                types.Tool(
                    name="add_mailbox_labels",
                    description="Add email to one or more mailboxes/folders while keeping existing labels. Use for multi-folder organization.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to label"
                            },
                            "mailboxIds": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Array of mailbox IDs to add (use find_mailbox or list_mailboxes to get IDs)"
                            }
                        },
                        "required": ["emailId", "mailboxIds"]
                    }
                ),
                types.Tool(
                    name="remove_mailbox_labels",
                    description="Remove email from one or more mailboxes/folders while keeping other labels. Use to remove from specific folders.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to unlabel"
                            },
                            "mailboxIds": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Array of mailbox IDs to remove (use find_mailbox or list_mailboxes to get IDs)"
                            }
                        },
                        "required": ["emailId", "mailboxIds"]
                    }
                ),
                types.Tool(
                    name="set_mailbox_labels",
                    description="Replace all mailbox labels with specified set. Use to move email to specific folders only.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to relabel"
                            },
                            "mailboxIds": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Array of mailbox IDs to set as the only labels (use find_mailbox or list_mailboxes to get IDs)"
                            }
                        },
                        "required": ["emailId", "mailboxIds"]
                    }
                ),
                types.Tool(
                    name="archive_email",
                    description="Archive email by removing from Inbox and marking as read. Standard email archiving operation.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to archive"
                            }
                        },
                        "required": ["emailId"]
                    }
                ),
                types.Tool(
                    name="delete_email",
                    description="Delete email by moving to Trash and removing all other labels. Standard email deletion.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "emailId": {
                                "type": "string",
                                "description": "ID of the email to delete"
                            }
                        },
                        "required": ["emailId"]
                    }
                )
            ]

        @self.server.call_tool()
        async def handle_call_tool(name: str, arguments: Dict[str, Any]) -> List[types.TextContent]:
            try:
                if name == "configure_fastmail":
                    return await self.configure_fastmail(arguments)
                elif name == "list_mailboxes":
                    return await self.list_mailboxes(arguments)
                elif name == "find_mailbox":
                    return await self.find_mailbox(arguments)
                elif name == "get_emails":
                    return await self.get_emails(arguments)
                elif name == "search_emails":
                    return await self.search_emails(arguments)
                elif name == "get_email_body":
                    return await self.get_email_body(arguments)
                elif name == "send_email":
                    return await self.send_email(arguments)
                elif name == "mark_email_read":
                    return await self.mark_email_read(arguments)
                elif name == "mark_email_unread":
                    return await self.mark_email_unread(arguments)
                elif name == "add_mailbox_labels":
                    return await self.add_mailbox_labels(arguments)
                elif name == "remove_mailbox_labels":
                    return await self.remove_mailbox_labels(arguments)
                elif name == "set_mailbox_labels":
                    return await self.set_mailbox_labels(arguments)
                elif name == "archive_email":
                    return await self.archive_email(arguments)
                elif name == "delete_email":
                    return await self.delete_email(arguments)
                else:
                    raise ValueError(f"Unknown tool: {name}")
            except Exception as e:
                return [types.TextContent(type="text", text=f"Error: {str(e)}")]

    async def configure_fastmail(self, args: Dict[str, Any]) -> List[types.TextContent]:
        self.api_token = args["apiToken"]
        
        # Get session info and account ID
        async with httpx.AsyncClient() as client:
            response = await client.get(
                FASTMAIL_SESSION_URL,
                headers={"Authorization": f"Bearer {self.api_token}"}
            )
            
            if response.status_code != 200:
                raise Exception(f"Failed to authenticate: {response.text}")
                
            self.session_data = response.json()
            
            # Use provided account ID or get primary account
            if args.get("accountId"):
                self.account_id = args["accountId"]
            else:
                self.account_id = self.session_data["primaryAccounts"]["urn:ietf:params:jmap:mail"]
        
        return [types.TextContent(
            type="text", 
            text=f"✅ FastMail configured successfully!\nAccount ID: {self.account_id}\nUsername: {self.session_data.get('username', 'N/A')}"
        )]

    async def make_jmap_request(self, method_calls: List[List[Any]]) -> Dict[str, Any]:
        if not self.api_token or not self.account_id:
            raise Exception("FastMail not configured. Use configure_fastmail first.")
        
        request_data = {
            "using": ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            "methodCalls": method_calls
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                FASTMAIL_API_URL,
                headers={
                    "Authorization": f"Bearer {self.api_token}",
                    "Content-Type": "application/json"
                },
                json=request_data
            )
            
            if response.status_code != 200:
                raise Exception(f"JMAP API error: {response.text}")
            
            return response.json()

    async def list_mailboxes(self, args: Dict[str, Any]) -> List[types.TextContent]:
        method_calls = [["Mailbox/get", {"accountId": self.account_id}, "a"]]
        result = await self.make_jmap_request(method_calls)
        
        mailboxes = result["methodResponses"][0][1]["list"]
        
        # Filter by role if specified
        if role_filter := args.get("role"):
            mailboxes = [mb for mb in mailboxes if mb.get("role") == role_filter]
        
        # Format output nicely
        output_lines = ["📁 **FastMail Mailboxes**\n"]
        for mb in mailboxes:
            role = mb.get("role", "folder")
            name = mb["name"]
            total_emails = mb.get("totalEmails", 0)
            unread_emails = mb.get("unreadEmails", 0)
            
            emoji = {
                "inbox": "📥",
                "drafts": "📝", 
                "sent": "📤",
                "trash": "🗑️",
                "archive": "📦",
                "junk": "🚫"
            }.get(role, "📁")
            
            output_lines.append(f"{emoji} **{name}** ({role})")
            output_lines.append(f"   ID: `{mb['id']}`")
            output_lines.append(f"   Emails: {total_emails} total, {unread_emails} unread\n")
        
        return [types.TextContent(type="text", text="\n".join(output_lines))]

    async def find_mailbox(self, args: Dict[str, Any]) -> List[types.TextContent]:
        method_calls = [["Mailbox/get", {"accountId": self.account_id}, "a"]]
        result = await self.make_jmap_request(method_calls)
        
        mailboxes = result["methodResponses"][0][1]["list"]
        found_mailboxes = []
        
        name_search = args.get("name", "").lower()
        role_search = args.get("role")
        
        for mb in mailboxes:
            if role_search and mb.get("role") == role_search:
                found_mailboxes.append(mb)
            elif name_search and name_search in mb["name"].lower():
                found_mailboxes.append(mb)
        
        if not found_mailboxes:
            return [types.TextContent(type="text", text="❌ No mailboxes found matching your criteria.")]
        
        output_lines = [f"🔍 **Found {len(found_mailboxes)} mailbox(es)**\n"]
        for mb in found_mailboxes:
            role = mb.get("role", "folder")
            emoji = {
                "inbox": "📥", "drafts": "📝", "sent": "📤", 
                "trash": "🗑️", "archive": "📦", "junk": "🚫"
            }.get(role, "📁")
            
            output_lines.append(f"{emoji} **{mb['name']}** ({role})")
            output_lines.append(f"   ID: `{mb['id']}`")
            output_lines.append(f"   Emails: {mb.get('totalEmails', 0)} total, {mb.get('unreadEmails', 0)} unread\n")
        
        return [types.TextContent(type="text", text="\n".join(output_lines))]

    async def resolve_mailbox_id(self, mailbox_id: Optional[str], mailbox_name: Optional[str]) -> str:
        """Helper to resolve mailbox ID from either ID or name"""
        if mailbox_id:
            return mailbox_id
            
        if not mailbox_name:
            raise Exception("Either mailboxId or mailboxName must be provided")
            
        # Find mailbox by name
        method_calls = [["Mailbox/get", {"accountId": self.account_id}, "a"]]
        result = await self.make_jmap_request(method_calls)
        mailboxes = result["methodResponses"][0][1]["list"]
        
        for mb in mailboxes:
            if mb["name"].lower() == mailbox_name.lower():
                return mb["id"]
                
        raise Exception(f"Mailbox '{mailbox_name}' not found")

    async def get_emails(self, args: Dict[str, Any]) -> List[types.TextContent]:
        mailbox_id = await self.resolve_mailbox_id(
            args.get("mailboxId"),
            args.get("mailboxName")
        )

        limit = args.get("limit", 20)
        offset = args.get("offset", 0)
        ascending = args.get("ascending", False)
        include_body = args.get("includeBody", False)
        unread = args.get("unread", False)

        # Properties to fetch
        properties = ["id", "subject", "from", "to", "receivedAt", "preview", "hasAttachment", "keywords", "mailboxIds"]
        if include_body:
            properties.extend(["bodyValues", "textBody", "htmlBody"])

        # Build filter
        email_filter = {"inMailbox": mailbox_id}
        if unread:
            email_filter["notKeyword"] = "$seen"

        # Build query parameters
        query_params = {
            "accountId": self.account_id,
            "filter": email_filter,
            "sort": [{"property": "receivedAt", "isAscending": ascending}],
            "limit": limit
        }
        if offset > 0:
            query_params["position"] = offset

        method_calls = [
            ["Mailbox/get", {"accountId": self.account_id}, "m"],
            ["Email/query", query_params, "q"],
            ["Email/get", {
                "accountId": self.account_id,
                "#ids": {"resultOf": "q", "name": "Email/query", "path": "/ids"},
                "properties": properties
            }, "g"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Build mailbox ID to name mapping
        mailboxes = result["methodResponses"][0][1]["list"]
        mailbox_map = {mb["id"]: mb["name"] for mb in mailboxes}

        emails = result["methodResponses"][2][1]["list"]

        if not emails:
            return [types.TextContent(type="text", text="📭 No emails found in this mailbox.")]

        output_lines = [f"📧 **Found {len(emails)} email(s)**\n"]

        for email in emails:
            # Extract sender info
            from_addr = email.get("from", [{}])[0]
            sender = from_addr.get("name", from_addr.get("email", "Unknown"))

            # Format received date
            received = email.get("receivedAt", "").split("T")[0] if email.get("receivedAt") else "Unknown"

            # Status indicators
            is_unread = "$seen" not in email.get("keywords", {})
            has_attachment = email.get("hasAttachment", False)

            status = "🔵" if is_unread else "⚪"
            attachment_icon = "📎" if has_attachment else ""

            output_lines.append(f"{status} **{email.get('subject', '(No subject)')}** {attachment_icon}")
            output_lines.append(f"   From: {sender}")
            output_lines.append(f"   Date: {received}")
            output_lines.append(f"   ID: `{email['id']}`")

            # Resolve mailbox IDs to names
            if email.get("mailboxIds"):
                mailbox_names = [mailbox_map.get(mb_id, mb_id) for mb_id in email["mailboxIds"].keys()]
                output_lines.append(f"   Labels: {', '.join(mailbox_names)}")

            if email.get("preview"):
                preview = email["preview"][:100] + "..." if len(email["preview"]) > 100 else email["preview"]
                output_lines.append(f"   Preview: _{preview}_")

            if include_body and email.get("bodyValues"):
                # Get text body if available
                for body_part in email.get("textBody", []):
                    if body_part["partId"] in email["bodyValues"]:
                        body_text = email["bodyValues"][body_part["partId"]]["value"]
                        body_preview = body_text[:300] + "..." if len(body_text) > 300 else body_text
                        output_lines.append(f"   Body: {body_preview}")
                        break

            output_lines.append("")

        return [types.TextContent(type="text", text="\n".join(output_lines))]

    async def search_emails(self, args: Dict[str, Any]) -> List[types.TextContent]:
        # Get all mailboxes first for name resolution
        mailboxes_call = [["Mailbox/get", {"accountId": self.account_id}, "m"]]
        mailboxes_result = await self.make_jmap_request(mailboxes_call)
        mailboxes = mailboxes_result["methodResponses"][0][1]["list"]
        mailbox_map = {mb["id"]: mb["name"] for mb in mailboxes}
        name_to_id_map = {mb["name"].lower(): mb["id"] for mb in mailboxes}

        # Helper function to resolve mailbox name or ID to ID
        def resolve_mailbox(name_or_id: str) -> Optional[str]:
            # Check if it's already an ID
            if name_or_id in mailbox_map:
                return name_or_id
            # Try to resolve by name (case-insensitive)
            return name_to_id_map.get(name_or_id.lower())

        # Build base JMAP filter from search criteria
        base_filters = []

        if mailbox_id := args.get("mailboxId"):
            base_filters.append({"inMailbox": mailbox_id})

        if keyword := args.get("keyword"):
            base_filters.append({"text": keyword})

        if from_email := args.get("from_email"):
            base_filters.append({"from": from_email})

        if to_email := args.get("to_email"):
            base_filters.append({"to": to_email})

        if subject := args.get("subject"):
            base_filters.append({"subject": subject})

        if "hasAttachment" in args:
            base_filters.append({"hasAttachment": args["hasAttachment"]})

        if before := args.get("before"):
            base_filters.append({"before": f"{before}T23:59:59Z"})

        if after := args.get("after"):
            base_filters.append({"after": f"{after}T00:00:00Z"})

        if args.get("unread"):
            base_filters.append({"notKeyword": "$seen"})

        # Handle inMailboxes (AND logic - must be in all specified mailboxes)
        if in_mailboxes := args.get("inMailboxes"):
            resolved_ids = [resolve_mailbox(mb) for mb in in_mailboxes]
            resolved_ids = [mb_id for mb_id in resolved_ids if mb_id]  # Filter out None values

            if not resolved_ids:
                return [types.TextContent(type="text", text="❌ None of the specified mailboxes in 'inMailboxes' were found.")]

            # Add each mailbox as a separate filter condition (will be AND'ed together)
            for mb_id in resolved_ids:
                base_filters.append({"inMailbox": mb_id})

        # Handle notInMailboxes (NOT logic - must not be in any)
        if not_in_mailboxes := args.get("notInMailboxes"):
            resolved_ids = [resolve_mailbox(mb) for mb in not_in_mailboxes]
            resolved_ids = [mb_id for mb_id in resolved_ids if mb_id]  # Filter out None values

            if not resolved_ids:
                return [types.TextContent(type="text", text="❌ None of the specified mailboxes in 'notInMailboxes' were found.")]

            # Add NOT condition for each mailbox
            for mb_id in resolved_ids:
                base_filters.append({
                    "operator": "NOT",
                    "conditions": [{"inMailbox": mb_id}]
                })

        if not base_filters:
            return [types.TextContent(type="text", text="❌ Please provide at least one search criterion.")]

        # Combine all filters with AND logic
        if len(base_filters) == 1:
            email_filter = base_filters[0]
        else:
            email_filter = {
                "operator": "AND",
                "conditions": base_filters
            }

        limit = args.get("limit", 20)
        offset = args.get("offset", 0)
        ascending = args.get("ascending", False)
        include_body = args.get("includeBody", False)

        properties = ["id", "subject", "from", "to", "receivedAt", "preview", "hasAttachment", "keywords", "mailboxIds"]
        if include_body:
            properties.extend(["bodyValues", "textBody", "htmlBody"])

        # Build query parameters
        query_params = {
            "accountId": self.account_id,
            "filter": email_filter,
            "sort": [{"property": "receivedAt", "isAscending": ascending}],
            "limit": limit
        }
        if offset > 0:
            query_params["position"] = offset

        method_calls = [
            ["Email/query", query_params, "q"],
            ["Email/get", {
                "accountId": self.account_id,
                "#ids": {"resultOf": "q", "name": "Email/query", "path": "/ids"},
                "properties": properties
            }, "g"]
        ]

        result = await self.make_jmap_request(method_calls)

        # We already have mailbox_map from earlier
        emails = result["methodResponses"][1][1]["list"]

        if not emails:
            return [types.TextContent(type="text", text="🔍 No emails found matching your search criteria.")]

        # Build search summary
        search_terms = []
        if args.get("keyword"):
            search_terms.append(f"keyword: '{args['keyword']}'")
        if args.get("from_email"):
            search_terms.append(f"from: '{args['from_email']}'")
        if args.get("subject"):
            search_terms.append(f"subject: '{args['subject']}'")
        if args.get("inMailboxes"):
            search_terms.append(f"in: {', '.join(args['inMailboxes'])}")
        if args.get("notInMailboxes"):
            search_terms.append(f"not in: {', '.join(args['notInMailboxes'])}")

        output_lines = [f"🔍 **Search Results** ({', '.join(search_terms)})", f"Found {len(emails)} email(s)\n"]

        for email in emails:
            from_addr = email.get("from", [{}])[0]
            sender = from_addr.get("name", from_addr.get("email", "Unknown"))
            received = email.get("receivedAt", "").split("T")[0] if email.get("receivedAt") else "Unknown"

            is_unread = "$seen" not in email.get("keywords", {})
            has_attachment = email.get("hasAttachment", False)

            status = "🔵" if is_unread else "⚪"
            attachment_icon = "📎" if has_attachment else ""

            output_lines.append(f"{status} **{email.get('subject', '(No subject)')}** {attachment_icon}")
            output_lines.append(f"   From: {sender} | Date: {received}")
            output_lines.append(f"   ID: `{email['id']}`")

            # Resolve mailbox IDs to names
            if email.get("mailboxIds"):
                mailbox_names = [mailbox_map.get(mb_id, mb_id) for mb_id in email["mailboxIds"].keys()]
                output_lines.append(f"   Labels: {', '.join(mailbox_names)}")

            if email.get("preview"):
                preview = email["preview"][:100] + "..." if len(email["preview"]) > 100 else email["preview"]
                output_lines.append(f"   _{preview}_")

            output_lines.append("")

        return [types.TextContent(type="text", text="\n".join(output_lines))]

    async def get_email_body(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]
        format_type = args.get("format", "text")
        
        properties = ["id", "subject", "from", "to", "receivedAt", "bodyValues", "textBody", "htmlBody"]
        
        method_calls = [
            ["Email/get", {
                "accountId": self.account_id,
                "ids": [email_id],
                "properties": properties
            }, "g"]
        ]
        
        result = await self.make_jmap_request(method_calls)
        emails = result["methodResponses"][0][1]["list"]
        
        if not emails:
            return [types.TextContent(type="text", text="❌ Email not found.")]
        
        email = emails[0]
        output_lines = [f"📧 **Email Body: {email.get('subject', '(No subject)')}**\n"]
        
        # Get text body
        if format_type in ["text", "both"] and email.get("textBody"):
            for body_part in email["textBody"]:
                if body_part["partId"] in email.get("bodyValues", {}):
                    body_text = email["bodyValues"][body_part["partId"]]["value"]
                    output_lines.append("**Text Body:**")
                    output_lines.append(body_text)
                    output_lines.append("")
                    break
        
        # Get HTML body  
        if format_type in ["html", "both"] and email.get("htmlBody"):
            for body_part in email["htmlBody"]:
                if body_part["partId"] in email.get("bodyValues", {}):
                    body_html = email["bodyValues"][body_part["partId"]]["value"]
                    output_lines.append("**HTML Body:**")
                    output_lines.append(f"```html\n{body_html}\n```")
                    break
        
        return [types.TextContent(type="text", text="\n".join(output_lines))]

    async def send_email(self, args: Dict[str, Any]) -> List[types.TextContent]:
        to_emails = [{"email": addr} for addr in args["to"]]
        cc_emails = [{"email": addr} for addr in args.get("cc", [])]
        bcc_emails = [{"email": addr} for addr in args.get("bcc", [])]
        
        subject = args["subject"]
        body = args["body"]
        is_html = args.get("isHtml", False)
        
        # Create email draft
        email_data = {
            "to": to_emails,
            "subject": subject,
            "bodyValues": {
                "body1": {
                    "value": body,
                    "type": "text/html" if is_html else "text/plain"
                }
            }
        }
        
        if is_html:
            email_data["htmlBody"] = [{"partId": "body1", "type": "text/html"}]
        else:
            email_data["textBody"] = [{"partId": "body1", "type": "text/plain"}]
        
        if cc_emails:
            email_data["cc"] = cc_emails
        if bcc_emails:
            email_data["bcc"] = bcc_emails
        
        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "create": {"draft": email_data}
            }, "e"],
            ["EmailSubmission/set", {
                "accountId": self.account_id,
                "create": {
                    "submission": {
                        "#emailId": {"resultOf": "e", "name": "Email/set", "path": "/created/draft/id"},
                        "envelope": {
                            "mailFrom": {"email": ""},  # Will be set by server
                            "rcptTo": to_emails + cc_emails + bcc_emails
                        }
                    }
                }
            }, "s"]
        ]
        
        result = await self.make_jmap_request(method_calls)
        
        # Check for errors
        email_result = result["methodResponses"][0][1]
        if email_result.get("notCreated"):
            error = list(email_result["notCreated"].values())[0]
            return [types.TextContent(type="text", text=f"❌ Failed to create email: {error['description']}")]
        
        submission_result = result["methodResponses"][1][1]
        if submission_result.get("notCreated"):
            error = list(submission_result["notCreated"].values())[0]
            return [types.TextContent(type="text", text=f"❌ Failed to send email: {error['description']}")]
        
        submission_id = list(submission_result["created"].values())[0]["id"]
        return [types.TextContent(type="text", text=f"✅ Email sent successfully! Submission ID: {submission_id}")]

    async def mark_email_read(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]

        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "update": {
                    email_id: {
                        "keywords/$seen": True
                    }
                }
            }, "u"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Check for errors
        set_result = result["methodResponses"][0][1]
        if set_result.get("notUpdated"):
            error = set_result["notUpdated"].get(email_id, {})
            return [types.TextContent(type="text", text=f"❌ Failed to mark email as read: {error.get('description', 'Unknown error')}")]

        return [types.TextContent(type="text", text=f"✅ Email marked as read")]

    async def mark_email_unread(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]

        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "update": {
                    email_id: {
                        "keywords/$seen": None
                    }
                }
            }, "u"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Check for errors
        set_result = result["methodResponses"][0][1]
        if set_result.get("notUpdated"):
            error = set_result["notUpdated"].get(email_id, {})
            return [types.TextContent(type="text", text=f"❌ Failed to mark email as unread: {error.get('description', 'Unknown error')}")]

        return [types.TextContent(type="text", text=f"✅ Email marked as unread")]

    async def add_mailbox_labels(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]
        mailbox_ids = args["mailboxIds"]

        if not mailbox_ids:
            return [types.TextContent(type="text", text="❌ At least one mailbox ID required")]

        # Build update object to add mailbox labels
        update_obj = {}
        for mailbox_id in mailbox_ids:
            update_obj[f"mailboxIds/{mailbox_id}"] = True

        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "update": {
                    email_id: update_obj
                }
            }, "u"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Check for errors
        set_result = result["methodResponses"][0][1]
        if set_result.get("notUpdated"):
            error = set_result["notUpdated"].get(email_id, {})
            return [types.TextContent(type="text", text=f"❌ Failed to add mailbox labels: {error.get('description', 'Unknown error')}")]

        return [types.TextContent(type="text", text=f"✅ Added email to {len(mailbox_ids)} mailbox(es)")]

    async def remove_mailbox_labels(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]
        mailbox_ids = args["mailboxIds"]

        if not mailbox_ids:
            return [types.TextContent(type="text", text="❌ At least one mailbox ID required")]

        # Build update object to remove mailbox labels
        update_obj = {}
        for mailbox_id in mailbox_ids:
            update_obj[f"mailboxIds/{mailbox_id}"] = None

        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "update": {
                    email_id: update_obj
                }
            }, "u"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Check for errors
        set_result = result["methodResponses"][0][1]
        if set_result.get("notUpdated"):
            error = set_result["notUpdated"].get(email_id, {})
            return [types.TextContent(type="text", text=f"❌ Failed to remove mailbox labels: {error.get('description', 'Unknown error')}")]

        return [types.TextContent(type="text", text=f"✅ Removed email from {len(mailbox_ids)} mailbox(es)")]

    async def set_mailbox_labels(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]
        mailbox_ids = args["mailboxIds"]

        if not mailbox_ids:
            return [types.TextContent(type="text", text="❌ At least one mailbox ID required")]

        # Build mailboxIds object
        mailbox_ids_obj = {mailbox_id: True for mailbox_id in mailbox_ids}

        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "update": {
                    email_id: {
                        "mailboxIds": mailbox_ids_obj
                    }
                }
            }, "u"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Check for errors
        set_result = result["methodResponses"][0][1]
        if set_result.get("notUpdated"):
            error = set_result["notUpdated"].get(email_id, {})
            return [types.TextContent(type="text", text=f"❌ Failed to set mailbox labels: {error.get('description', 'Unknown error')}")]

        return [types.TextContent(type="text", text=f"✅ Set email to {len(mailbox_ids)} mailbox(es)")]

    async def archive_email(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]

        # Find Inbox and Archive mailboxes
        method_calls = [["Mailbox/get", {"accountId": self.account_id}, "a"]]
        result = await self.make_jmap_request(method_calls)

        if not result.get("methodResponses") or len(result["methodResponses"]) == 0:
            return [types.TextContent(type="text", text=f"❌ Failed to retrieve mailboxes")]

        mailboxes = result["methodResponses"][0][1].get("list", [])

        inbox_id = None
        archive_id = None
        for mb in mailboxes:
            if mb.get("role") == "inbox":
                inbox_id = mb["id"]
            elif mb.get("role") == "archive":
                archive_id = mb["id"]

        if not archive_id:
            return [types.TextContent(type="text", text=f"❌ Archive mailbox not found")]

        # Build update: remove from Inbox (if present), add to Archive, mark as read
        update_obj = {
            "keywords/$seen": True,
            f"mailboxIds/{archive_id}": True
        }
        if inbox_id:
            update_obj[f"mailboxIds/{inbox_id}"] = None

        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "update": {
                    email_id: update_obj
                }
            }, "u"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Check for errors
        set_result = result["methodResponses"][0][1]
        if set_result.get("notUpdated"):
            error = set_result["notUpdated"].get(email_id, {})
            return [types.TextContent(type="text", text=f"❌ Failed to archive email: {error.get('description', 'Unknown error')}")]

        return [types.TextContent(type="text", text=f"✅ Email archived (moved to Archive and marked as read)")]

    async def delete_email(self, args: Dict[str, Any]) -> List[types.TextContent]:
        email_id = args["emailId"]

        # Find Trash mailbox
        method_calls = [["Mailbox/get", {"accountId": self.account_id}, "a"]]
        result = await self.make_jmap_request(method_calls)

        if not result.get("methodResponses") or len(result["methodResponses"]) == 0:
            return [types.TextContent(type="text", text=f"❌ Failed to retrieve mailboxes")]

        mailboxes = result["methodResponses"][0][1].get("list", [])

        trash_id = None
        for mb in mailboxes:
            if mb.get("role") == "trash":
                trash_id = mb["id"]
                break

        if not trash_id:
            return [types.TextContent(type="text", text=f"❌ Trash mailbox not found")]

        # Replace all mailboxIds with only Trash
        method_calls = [
            ["Email/set", {
                "accountId": self.account_id,
                "update": {
                    email_id: {
                        "mailboxIds": {trash_id: True}
                    }
                }
            }, "u"]
        ]

        result = await self.make_jmap_request(method_calls)

        # Check for errors
        set_result = result["methodResponses"][0][1]
        if set_result.get("notUpdated"):
            error = set_result["notUpdated"].get(email_id, {})
            return [types.TextContent(type="text", text=f"❌ Failed to delete email: {error.get('description', 'Unknown error')}")]

        return [types.TextContent(type="text", text=f"✅ Email moved to Trash")]

async def main():
    server = FastMailMCPServer()

    # Autoconfigure if environment variable is set
    if server.api_token:
        print("Found FASTMAIL_API_TOKEN, attempting autoconfiguration...", file=sys.stderr)
        try:
            account_id = os.environ.get("FASTMAIL_ACCOUNT_ID")
            args = {"apiToken": server.api_token}
            if account_id:
                args["accountId"] = account_id
            result = await server.configure_fastmail(args)
            print(f"Autoconfiguration successful! Account ID: {server.account_id}", file=sys.stderr)
        except Exception as e:
            print(f"Warning: Autoconfiguration failed: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc(file=sys.stderr)
    else:
        print("No FASTMAIL_API_TOKEN found in environment, skipping autoconfiguration", file=sys.stderr)

    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="fastmail",
                server_version="0.1.0",
                capabilities=server.server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={}
                )
            )
        )

if __name__ == "__main__":
    asyncio.run(main())
